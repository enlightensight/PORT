import json
import logging
from sqlalchemy import text

from app.core.database import async_session
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


async def load_active_jobs():
    """Load active jobs from DB into Redis for fast lookup."""
    redis = get_redis()
    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                       status, assigned_at::text, priority
                FROM jobs
                WHERE status IN ('assigned', 'in_progress')
            """)
        )
        jobs = result.fetchall()
        for job in jobs:
            job_data = {
                "job_id": job[0],
                "vehicle_id": job[1],
                "container_id": job[2] or "",
                "pickup_zone": job[3],
                "drop_zone": job[4],
                "status": job[5],
                "assigned_at": job[6],
                "priority": str(job[7]),
            }
            await redis.hset(f"job:{job[1]}", mapping=job_data)
        logger.info(f"Loaded {len(jobs)} active jobs into Redis")


async def get_vehicle_job(vehicle_id: str) -> dict | None:
    """Get active job for a vehicle from Redis."""
    redis = get_redis()
    data = await redis.hgetall(f"job:{vehicle_id}")
    return data if data else None


async def get_all_active_jobs() -> list[dict]:
    """Get all active jobs."""
    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                       status, assigned_at::text, priority
                FROM jobs
                WHERE status IN ('assigned', 'in_progress')
                ORDER BY assigned_at DESC
            """)
        )
        return [
            {
                "job_id": r[0], "vehicle_id": r[1], "container_id": r[2] or "",
                "pickup_zone": r[3], "drop_zone": r[4], "status": r[5],
                "assigned_at": r[6], "priority": r[7],
            }
            for r in result.fetchall()
        ]


async def check_deviation(vehicle_id: str, current_zone: str | None) -> bool:
    """Check if vehicle is deviating from its assigned job zones."""
    job = await get_vehicle_job(vehicle_id)
    if not job:
        return False

    expected_zones = {job["pickup_zone"], job["drop_zone"]}
    # If the vehicle is not in any zone or is in an expected zone, no deviation
    if not current_zone or current_zone in expected_zones:
        return False

    return True
