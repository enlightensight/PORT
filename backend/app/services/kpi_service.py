import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import text

from app.core.database import async_session
from app.core.redis import get_redis
from app.services.gate_service import get_gate_queue_summary

logger = logging.getLogger(__name__)


async def compute_kpis() -> dict:
    """Compute fleet KPIs from Redis live state and database."""
    redis = get_redis()

    total = 0
    active = 0
    idle = 0
    offline = 0

    async for key in redis.scan_iter("vehicle:*"):
        state = await redis.hgetall(key)
        if not state:
            continue
        total += 1
        status = state.get("status", "offline")
        if status == "moving":
            active += 1
        elif status == "idle":
            idle += 1
        else:
            offline += 1

    # Count active alerts (unacknowledged)
    async with async_session() as session:
        result = await session.execute(
            text("SELECT COUNT(*) FROM alerts WHERE acknowledged = false")
        )
        alert_count = int(result.scalar() or 0)

        # Average job time for completed jobs in last 8 hours
        result = await session.execute(
            text("""
                SELECT COALESCE(
                    AVG(EXTRACT(EPOCH FROM (completed_at - assigned_at)) / 60),
                    12.0
                )
                FROM jobs
                WHERE status = 'completed'
                AND completed_at > NOW() - INTERVAL '8 hours'
            """)
        )
        avg_job_time = round(float(result.scalar() or 12.0), 1)

    try:
        gate_summary = await get_gate_queue_summary()
    except Exception:
        gate_summary = {}

    return {
        "total_vehicles": total,
        "active": active,
        "idle": idle,
        "offline": offline,
        "alerts": alert_count,
        "avg_job_time_min": avg_job_time,
        "gate_queue_length": int(gate_summary.get("queue_length", 0)),
        "gate_active_passes": int(gate_summary.get("active_passes", 0)),
        "gate_throughput_8h": int(gate_summary.get("throughput_8h", 0)),
        "gate_throughput_per_hour": float(gate_summary.get("throughput_per_hour", 0)),
        "gate_avg_wait_min": float(gate_summary.get("avg_wait_min", 0.0)),
        "gate_slot_adherence_pct": float(gate_summary.get("slot_adherence_pct", 0.0)),
    }
