from fastapi import APIRouter, UploadFile, File
from sqlalchemy import text

from app.core.database import async_session
from app.services.job_correlation import load_active_jobs
from app.services.tos_adapter import import_csv_jobs

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(status: str | None = None):
    """Get jobs, optionally filtered by status."""
    async with async_session() as session:
        if status:
            result = await session.execute(
                text("""
                    SELECT job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                           status, assigned_at::text, priority
                    FROM jobs WHERE status = :status ORDER BY assigned_at DESC
                """),
                {"status": status}
            )
        else:
            result = await session.execute(
                text("""
                    SELECT job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                           status, assigned_at::text, priority
                    FROM jobs ORDER BY assigned_at DESC LIMIT 50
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


@router.post("/import-csv")
async def import_csv(file: UploadFile = File(...)):
    """Import TOS jobs from CSV file."""
    content = await file.read()
    result = await import_csv_jobs(content, filename=file.filename)
    await load_active_jobs()
    return {"imported": result.get("imported", 0), "connector_key": result.get("connector_key")}
