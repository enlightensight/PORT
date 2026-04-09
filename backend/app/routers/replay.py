from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Query

from app.services.replay_service import get_replay_data

router = APIRouter(prefix="/api/replay", tags=["replay"])


@router.get("/{vehicle_id}")
async def replay(
    vehicle_id: str,
    start: str | None = Query(None, description="ISO datetime start"),
    end: str | None = Query(None, description="ISO datetime end"),
    hours: int = Query(24, description="Hours to look back if no start/end"),
):
    """Get historical replay data for a vehicle."""
    now = datetime.now(timezone.utc)
    if start and end:
        dt_start = datetime.fromisoformat(start)
        dt_end = datetime.fromisoformat(end)
    else:
        dt_end = now
        dt_start = now - timedelta(hours=hours)

    data = await get_replay_data(vehicle_id, dt_start, dt_end)
    return data
