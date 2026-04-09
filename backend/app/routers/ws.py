import json
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import text

from app.core.database import async_session
from app.core.redis import get_redis
from app.services.websocket_manager import ws_manager
from app.services.kpi_service import compute_kpis
from app.services.job_correlation import get_vehicle_job

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        # Send initial state dump
        await _send_initial_state(ws)
        # Keep connection alive, handle client messages
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        ws_manager.disconnect(ws)


async def _send_initial_state(ws: WebSocket):
    """Send current state of all vehicles and KPIs on connect."""
    redis = get_redis()
    vehicles = []

    # Load vehicle metadata from DB for fields not in Redis
    vehicle_meta = {}
    async with async_session() as session:
        result = await session.execute(
            text("SELECT vehicle_id, vehicle_type, driver_name FROM vehicles ORDER BY vehicle_id")
        )
        for row in result.fetchall():
            vehicle_meta[row[0]] = {"vehicle_type": row[1], "driver_name": row[2] or ""}

    # Build vehicle list from Redis live state + DB metadata
    seen = set()
    async for key in redis.scan_iter("vehicle:*"):
        state = await redis.hgetall(key)
        if state:
            vid = state.get("vehicle_id", "")
            seen.add(vid)
            meta = vehicle_meta.get(vid, {})
            job = await get_vehicle_job(vid)
            vehicles.append({
                "vehicle_id": vid,
                "vehicle_type": state.get("vehicle_type") or meta.get("vehicle_type", "ITV"),
                "driver_name": state.get("driver_name") or meta.get("driver_name", ""),
                "latitude": float(state["latitude"]) if state.get("latitude") else None,
                "longitude": float(state["longitude"]) if state.get("longitude") else None,
                "raw_latitude": float(state["raw_latitude"]) if state.get("raw_latitude") else None,
                "raw_longitude": float(state["raw_longitude"]) if state.get("raw_longitude") else None,
                "is_display_snapped": state.get("is_display_snapped") == "1",
                "heading": float(state["heading"]) if state.get("heading") else None,
                "speed": float(state.get("speed", 0)),
                "zone_id": state.get("zone_id") or None,
                "lane_id": state.get("lane_id") or None,
                "grid_cell_id": state.get("grid_cell_id") or None,
                "lane_distance_m": float(state["lane_distance_m"]) if state.get("lane_distance_m") else None,
                "map_confidence": float(state["map_confidence"]) if state.get("map_confidence") else None,
                "status": state.get("status", "offline"),
                "last_update": state.get("last_update"),
                "active_job": job if job else None,
            })

    # Include vehicles from DB that haven't reported telemetry yet
    for vid, meta in vehicle_meta.items():
        if vid not in seen:
            job = await get_vehicle_job(vid)
            vehicles.append({
                "vehicle_id": vid,
                "vehicle_type": meta["vehicle_type"],
                "driver_name": meta["driver_name"],
                "latitude": None,
                "longitude": None,
                "raw_latitude": None,
                "raw_longitude": None,
                "is_display_snapped": False,
                "heading": None,
                "speed": 0,
                "zone_id": None,
                "lane_id": None,
                "grid_cell_id": None,
                "lane_distance_m": None,
                "map_confidence": None,
                "status": "offline",
                "last_update": None,
                "active_job": job if job else None,
            })

    # Send recent unacknowledged alerts
    async with async_session() as session:
        # Load Zones
        z_res = await session.execute(text("SELECT zone_id, zone_name, zone_type, color, ST_AsGeoJSON(geometry)::json as geom FROM zones"))
        zones = []
        for r in z_res.fetchall():
            coords = r[4].get("coordinates", [[]])[0] if r[4] else []
            zones.append({"zone_id": r[0], "zone_name": r[1], "zone_type": r[2], "color": r[3], "coordinates": coords})

        # Load Lanes
        l_res = await session.execute(text("SELECT lane_id, lane_name, lane_type, ST_AsGeoJSON(geometry)::json as geom FROM terminal_lanes"))
        lanes = []
        for r in l_res.fetchall():
            lanes.append({"lane_id": r[0], "lane_name": r[1], "lane_type": r[2], "geometry": r[3]})

        # Load Grid Cells
        g_res = await session.execute(text("SELECT grid_cell_id, zone_id, block_code, row_code, bay_code, ST_AsGeoJSON(geometry)::json as geom FROM yard_grid_cells"))
        grids = []
        for r in g_res.fetchall():
            grids.append({
                "grid_cell_id": r[0], "zone_id": r[1], 
                "block": r[2], "row": r[3], "bay": r[4], 
                "geometry": r[5]
            })

        result = await session.execute(
            text("""
                SELECT id::text, vehicle_id, alert_type, severity, message,
                       acknowledged, created_at::text
                FROM alerts WHERE acknowledged = false
                ORDER BY created_at DESC LIMIT 50
            """)
        )
        alerts = [
            {
                "id": r[0], "vehicle_id": r[1], "alert_type": r[2],
                "severity": r[3], "message": r[4], "acknowledged": r[5],
                "created_at": r[6],
            }
            for r in result.fetchall()
        ]
    
    # Combined payload
    payload = {
        "vehicles": vehicles,
        "zones": zones,
        "lanes": lanes,
        "grids": grids
    }
    await ws.send_text(json.dumps({"type": "initial_state", "data": payload}))

    if alerts:
        await ws.send_text(json.dumps({"type": "initial_alerts", "data": alerts}))

    # Send KPIs
    kpis = await compute_kpis()
    await ws.send_text(json.dumps({"type": "kpis", "data": kpis}))
