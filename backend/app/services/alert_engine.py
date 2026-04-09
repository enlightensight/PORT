import logging
import asyncio
from datetime import datetime, timezone, timedelta

from sqlalchemy import text

from app.config import settings
from app.core.database import async_session
from app.core.redis import get_redis
from app.services.job_correlation import get_vehicle_job
from app.services.websocket_manager import ws_manager

logger = logging.getLogger(__name__)

# Track when deviations/idle started to enforce time thresholds
_deviation_start: dict[str, datetime] = {}
_idle_start: dict[str, datetime] = {}
# Track recently fired alerts to avoid duplicates
_recent_alerts: dict[str, datetime] = {}


async def start_alert_engine():
    """Background loop checking alert conditions every N seconds."""
    logger.info("Alert engine started")
    while True:
        try:
            await _check_alerts()
        except Exception as e:
            logger.error(f"Alert engine error: {e}")
        await asyncio.sleep(settings.alert_check_interval_sec)


async def _check_alerts():
    redis = get_redis()
    now = datetime.now(timezone.utc)

    # Get all vehicle keys from Redis
    keys = []
    async for key in redis.scan_iter("vehicle:*"):
        keys.append(key)

    for key in keys:
        state = await redis.hgetall(key)
        if not state:
            continue

        vid = state.get("vehicle_id", "")
        status = state.get("status", "offline")
        zone_id = state.get("zone_id", "")
        last_update_str = state.get("last_update", "")
        speed = float(state.get("speed", "0"))

        if not last_update_str:
            continue

        last_update = datetime.fromisoformat(last_update_str)

        # Rule 1: Offline detection (no signal > 2 min)
        time_since_update = (now - last_update).total_seconds()
        if time_since_update > settings.offline_timeout_sec:
            await _fire_alert(vid, "offline", "high",
                              f"{vid} offline -no signal for {int(time_since_update)}s")

        # Rule 2: Deviation from job zone > 3 min
        job = await get_vehicle_job(vid)
        if job and zone_id:
            expected = {job.get("pickup_zone", ""), job.get("drop_zone", "")}
            if zone_id not in expected and zone_id != "":
                if vid not in _deviation_start:
                    _deviation_start[vid] = now
                elif (now - _deviation_start[vid]).total_seconds() > settings.deviation_timeout_sec:
                    await _fire_alert(vid, "deviation", "high",
                                      f"{vid} deviating from Job #{job['job_id']} -in {zone_id}, expected at {job['drop_zone']}")
            else:
                _deviation_start.pop(vid, None)
        else:
            _deviation_start.pop(vid, None)

        # Rule 3: Idle with active job > 5 min
        if job and speed < 2:
            if vid not in _idle_start:
                _idle_start[vid] = now
            elif (now - _idle_start[vid]).total_seconds() > settings.idle_with_job_timeout_sec:
                idle_min = int((now - _idle_start[vid]).total_seconds() / 60)
                await _fire_alert(vid, "idle_with_job", "medium",
                                  f"{vid} idle {idle_min}m with active Job #{job['job_id']}")
        else:
            _idle_start.pop(vid, None)


async def _fire_alert(vehicle_id: str, alert_type: str, severity: str, message: str):
    """Create alert if not recently fired for the same vehicle+type."""
    key = f"{vehicle_id}:{alert_type}"
    now = datetime.now(timezone.utc)

    # Deduplicate: don't fire same alert within 60 seconds
    if key in _recent_alerts and (now - _recent_alerts[key]).total_seconds() < 60:
        return

    _recent_alerts[key] = now

    async with async_session() as session:
        result = await session.execute(
            text("""
                INSERT INTO alerts (vehicle_id, alert_type, severity, message, created_at)
                VALUES (:vid, :type, :sev, :msg, :now)
                RETURNING id::text, created_at::text
            """),
            {"vid": vehicle_id, "type": alert_type, "sev": severity, "msg": message, "now": now}
        )
        row = result.fetchone()
        await session.commit()

    alert_data = {
        "id": row[0],
        "vehicle_id": vehicle_id,
        "alert_type": alert_type,
        "severity": severity,
        "message": message,
        "acknowledged": False,
        "created_at": row[1],
    }
    await ws_manager.broadcast({"type": "alert", "data": alert_data})
    logger.warning(f"ALERT: {message}")
