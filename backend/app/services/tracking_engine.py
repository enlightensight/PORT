import logging
from datetime import datetime, timezone

from sqlalchemy import text

from app.config import settings
from app.core.database import async_session
from app.core.redis import get_redis
from app.services.geofence_processor import detect_zone
from app.services.map_matching import compute_display_position, match_map_context_with_history
from app.services.websocket_manager import ws_manager

logger = logging.getLogger(__name__)

# Cache vehicle metadata (vehicle_type, driver_name) to avoid repeated DB lookups
_vehicle_meta: dict[str, dict] = {}


async def _get_vehicle_meta(vid: str) -> dict:
    """Get vehicle_type and driver_name from cache or DB."""
    if vid not in _vehicle_meta:
        async with async_session() as session:
            result = await session.execute(
                text("SELECT vehicle_type, driver_name FROM vehicles WHERE vehicle_id = :vid"),
                {"vid": vid}
            )
            row = result.fetchone()
            if row:
                _vehicle_meta[vid] = {"vehicle_type": row[0], "driver_name": row[1] or ""}
            else:
                _vehicle_meta[vid] = {"vehicle_type": "ITV", "driver_name": ""}
    return _vehicle_meta[vid]


async def process_telemetry(payload: dict):
    """Process a single telemetry message from MQTT.

    Pipeline: parse → detect zone → persist to DB → update Redis → broadcast WS
    """
    vid = payload.get("vid")
    ts = payload.get("ts")
    lat = payload.get("lat")
    lng = payload.get("lng")
    hdg = payload.get("hdg", 0)
    spd = payload.get("spd", 0)
    acc = payload.get("acc")

    logger.info(f"Processing telemetry for {vid}: lat={lat}, lng={lng}, spd={spd}")

    if not all([vid, ts, lat, lng]):
        return

    time = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
    
    # Get vehicle metadata early to use vehicle_type for logic
    meta = await _get_vehicle_meta(vid)
    v_type = meta["vehicle_type"].upper()

    redis = get_redis()
    prev_state = await redis.hgetall(f"vehicle:{vid}")
    prev_zone = prev_state.get("zone_id")
    prev_lane = prev_state.get("lane_id") or None

    async with async_session() as session:
        # Detect zone via PostGIS
        zone_id = await detect_zone(lat, lng, session)
        map_match = await match_map_context_with_history(
            lat=lat,
            lng=lng,
            session=session,
            previous_lane_id=prev_lane,
            heading=float(hdg) if hdg is not None else None,
        )
        display_lat, display_lng, snapped_for_display = compute_display_position(
            raw_latitude=lat,
            raw_longitude=lng,
            match=map_match,
            snap_threshold_m=settings.map_display_snap_threshold_m,
        )

        # Check for zone transition
        if prev_zone != zone_id:
            if prev_zone:
                await session.execute(
                    text("INSERT INTO zone_events (time, vehicle_id, zone_id, event_type) VALUES (:t, :v, :z, 'exit')"),
                    {"t": time, "v": vid, "z": prev_zone}
                )
            if zone_id:
                await session.execute(
                    text("INSERT INTO zone_events (time, vehicle_id, zone_id, event_type) VALUES (:t, :v, :z, 'enter')"),
                    {"t": time, "v": vid, "z": zone_id}
                )

        # Persist telemetry to TimescaleDB
        await session.execute(
            text("""
                INSERT INTO telemetry (
                    time, vehicle_id, latitude, longitude, heading, speed, accuracy, zone_id,
                    lane_id, grid_cell_id, lane_distance_m, map_confidence, point
                )
                VALUES (:time, :vid, :lat, :lng, :hdg, :spd, :acc, :zone,
                        :lane_id, :grid_cell_id, :lane_distance_m, :map_confidence,
                        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326))
            """),
            {
                "time": time,
                "vid": vid,
                "lat": lat,
                "lng": lng,
                "hdg": hdg,
                "spd": spd,
                "acc": acc,
                "zone": zone_id,
                "lane_id": map_match.lane_id,
                "grid_cell_id": map_match.grid_cell_id,
                "lane_distance_m": map_match.lane_distance_m,
                "map_confidence": map_match.map_confidence,
            }
        )

        # Update vehicle status
        # Lower threshold for RTGs which move slowly
        moving_threshold = 0.5 if v_type == "RTG" else 2.0
        status = "moving" if spd > moving_threshold else "idle"
        
        await session.execute(
            text("UPDATE vehicles SET status = :status WHERE vehicle_id = :vid"),
            {"status": status, "vid": vid}
        )

        await session.commit()

    # Update Redis live state
    state = {
        "vehicle_id": vid,
        "vehicle_type": meta["vehicle_type"],
        "driver_name": meta["driver_name"],
        "latitude": str(display_lat),
        "longitude": str(display_lng),
        "raw_latitude": str(lat),
        "raw_longitude": str(lng),
        "heading": str(hdg),
        "speed": str(spd),
        "accuracy": str(acc) if acc else "",
        "zone_id": zone_id or "",
        "lane_id": map_match.lane_id or "",
        "grid_cell_id": map_match.grid_cell_id or "",
        "lane_distance_m": str(map_match.lane_distance_m) if map_match.lane_distance_m is not None else "",
        "map_confidence": str(map_match.map_confidence),
        "is_display_snapped": "1" if snapped_for_display else "0",
        "status": status,
        "last_update": time.isoformat(),
    }
    await redis.hset(f"vehicle:{vid}", mapping=state)

    # Broadcast to WebSocket clients
    ws_data = {
        "vehicle_id": vid,
        "vehicle_type": meta["vehicle_type"],
        "driver_name": meta["driver_name"],
        "latitude": display_lat,
        "longitude": display_lng,
        "raw_latitude": lat,
        "raw_longitude": lng,
        "heading": hdg,
        "speed": spd,
        "zone_id": zone_id,
        "lane_id": map_match.lane_id,
        "grid_cell_id": map_match.grid_cell_id,
        "lane_distance_m": map_match.lane_distance_m,
        "map_confidence": map_match.map_confidence,
        "is_display_snapped": snapped_for_display,
        "status": status,
        "last_update": time.isoformat(),
    }
    await ws_manager.broadcast({"type": "vehicle_update", "data": ws_data})
