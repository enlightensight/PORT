from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import async_session
from app.core.redis import get_redis
from app.services.job_correlation import get_vehicle_job

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


@router.get("")
async def list_vehicles():
    """Get all vehicles with their live state from Redis."""
    redis = get_redis()
    vehicles = []

    async with async_session() as session:
        result = await session.execute(
            text("SELECT vehicle_id, vehicle_type, driver_name, status FROM vehicles ORDER BY vehicle_id")
        )
        for row in result.fetchall():
            vid = row[0]
            state = await redis.hgetall(f"vehicle:{vid}")
            job = await get_vehicle_job(vid)
            vehicles.append({
                "vehicle_id": vid,
                "vehicle_type": row[1],
                "driver_name": row[2],
                "status": state.get("status", row[3]),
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
                "last_update": state.get("last_update"),
                "active_job": job if job else None,
            })

    return vehicles


@router.get("/{vehicle_id}")
async def get_vehicle(vehicle_id: str):
    """Get single vehicle with detail info."""
    redis = get_redis()
    state = await redis.hgetall(f"vehicle:{vehicle_id}")
    job = await get_vehicle_job(vehicle_id)

    async with async_session() as session:
        result = await session.execute(
            text("SELECT vehicle_id, vehicle_type, driver_name FROM vehicles WHERE vehicle_id = :vid"),
            {"vid": vehicle_id}
        )
        row = result.fetchone()
        if not row:
            return {"error": "Vehicle not found"}

    return {
        "vehicle_id": row[0],
        "vehicle_type": row[1],
        "driver_name": row[2],
        "status": state.get("status", "offline"),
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
        "last_update": state.get("last_update"),
        "active_job": job if job else None,
    }


@router.get("/{vehicle_id}/breadcrumbs")
async def get_breadcrumbs(vehicle_id: str, limit: int = 100):
    """Get recent telemetry breadcrumbs for a vehicle."""
    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT time::text, latitude, longitude, heading, speed, zone_id,
                       lane_id, grid_cell_id, lane_distance_m, map_confidence
                FROM telemetry
                WHERE vehicle_id = :vid
                ORDER BY time DESC
                LIMIT :lim
            """),
            {"vid": vehicle_id, "lim": limit}
        )
        points = [
            {
                "time": r[0], "latitude": r[1], "longitude": r[2],
                "heading": r[3], "speed": r[4], "zone_id": r[5],
                "lane_id": r[6], "grid_cell_id": r[7], "lane_distance_m": r[8], "map_confidence": r[9],
            }
            for r in result.fetchall()
        ]
    points.reverse()
    return points
