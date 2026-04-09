from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, field_validator

from app.schemas.schemas import GatePassOut, GateQueueSummary
from app.services.gate_service import (
    create_gate_pass,
    get_gate_queue_summary,
    list_gate_passes,
    list_gate_slots,
    update_gate_pass_status,
)

router = APIRouter(prefix="/api/gate", tags=["gate"])


class GatePassCreate(BaseModel):
    vehicle_id: str
    job_id: str | None = None
    container_id: str | None = None
    gate_id: str | None = None
    gate_slot_id: str | None = None
    slot_id: str | None = None
    scheduled_at: datetime | None = None
    slot_start: datetime | None = None
    direction: str = "inbound"
    status: str = "issued"
    lane_id: str | None = None
    notes: str | None = None

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, value: str) -> str:
        direction = value.strip().lower()
        if direction not in {"inbound", "outbound"}:
            raise ValueError("direction must be inbound or outbound")
        return direction

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        status = value.strip().lower()
        if status not in {"issued", "checked_in", "loaded", "checked_out", "cancelled"}:
            raise ValueError("Unsupported gate pass status")
        return status


class GatePassStatusUpdate(BaseModel):
    status: str
    actor: str | None = None
    notes: str | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        status = value.strip().lower()
        if status not in {"issued", "checked_in", "loaded", "checked_out", "cancelled"}:
            raise ValueError("Unsupported gate pass status")
        return status


@router.get("/queue/summary")
async def queue_summary(gate_id: str | None = None) -> GateQueueSummary:
    """Return the gate queue snapshot used by the dashboard and KPI tiles."""
    return await get_gate_queue_summary(gate_id=gate_id)


@router.get("/passes")
async def get_passes(
    gate_id: str | None = None,
    vehicle_id: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[GatePassOut]:
    return await list_gate_passes(limit=limit, gate_id=gate_id, vehicle_id=vehicle_id, status=status)


@router.post("/passes")
async def issue_pass(body: GatePassCreate):
    return await create_gate_pass(body.model_dump())


@router.post("/passes/{pass_id}/status")
async def post_pass_status(pass_id: str, body: GatePassStatusUpdate):
    return await update_gate_pass_status(pass_id, body.status, actor=body.actor, notes=body.notes)


@router.patch("/passes/{pass_id}")
async def patch_pass_status(pass_id: str, body: GatePassStatusUpdate):
    # Backward-compatible alias.
    return await update_gate_pass_status(pass_id, body.status, actor=body.actor, notes=body.notes)


@router.get("/slots")
async def get_slots(gate_id: str | None = None, limit: int = 50):
    return await list_gate_slots(gate_id=gate_id, limit=limit)
