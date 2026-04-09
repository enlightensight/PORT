from datetime import datetime, timezone
from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import async_session

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
async def list_alerts(acknowledged: bool | None = None, limit: int = 50):
    """Get recent alerts."""
    async with async_session() as session:
        if acknowledged is not None:
            result = await session.execute(
                text("""
                    SELECT id::text, vehicle_id, alert_type, severity, message,
                           acknowledged, created_at::text
                    FROM alerts WHERE acknowledged = :ack
                    ORDER BY created_at DESC LIMIT :lim
                """),
                {"ack": acknowledged, "lim": limit}
            )
        else:
            result = await session.execute(
                text("""
                    SELECT id::text, vehicle_id, alert_type, severity, message,
                           acknowledged, created_at::text
                    FROM alerts ORDER BY created_at DESC LIMIT :lim
                """),
                {"lim": limit}
            )
        return [
            {
                "id": r[0], "vehicle_id": r[1], "alert_type": r[2],
                "severity": r[3], "message": r[4], "acknowledged": r[5],
                "created_at": r[6],
            }
            for r in result.fetchall()
        ]


@router.post("/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: str):
    """Acknowledge an alert."""
    async with async_session() as session:
        await session.execute(
            text("""
                UPDATE alerts SET acknowledged = true, acknowledged_at = :now
                WHERE id = :aid::uuid
            """),
            {"aid": alert_id, "now": datetime.now(timezone.utc)}
        )
        await session.commit()
    return {"status": "acknowledged"}
