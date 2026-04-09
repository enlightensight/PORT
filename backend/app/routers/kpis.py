from fastapi import APIRouter

from app.services.kpi_service import compute_kpis

router = APIRouter(prefix="/api/kpis", tags=["kpis"])


@router.get("")
async def get_kpis():
    """Get current fleet KPIs."""
    return await compute_kpis()
