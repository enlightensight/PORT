from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from app.core.database import async_session
from app.services.websocket_manager import ws_manager

router = APIRouter(prefix="/api/admin", tags=["admin"])


class VehicleCreate(BaseModel):
    vehicle_id: str
    vehicle_type: str = "ITV"
    driver_name: str | None = None


class VehicleUpdate(BaseModel):
    driver_name: str | None = None
    vehicle_type: str | None = None
    status: str | None = None


@router.post("/vehicles")
async def create_vehicle(body: VehicleCreate):
    async with async_session() as session:
        # Check if vehicle_id already exists
        existing = await session.execute(
            text("SELECT vehicle_id FROM vehicles WHERE vehicle_id = :vid"),
            {"vid": body.vehicle_id}
        )
        if existing.fetchone():
            raise HTTPException(400, f"Vehicle {body.vehicle_id} already exists")

        await session.execute(
            text("""
                INSERT INTO vehicles (vehicle_id, vehicle_type, driver_name)
                VALUES (:vid, :vtype, :driver)
            """),
            {"vid": body.vehicle_id, "vtype": body.vehicle_type.upper(), "driver": body.driver_name}
        )
        await session.commit()
    return {"status": "created", "vehicle_id": body.vehicle_id}


@router.put("/vehicles/{vehicle_id}")
async def update_vehicle(vehicle_id: str, body: VehicleUpdate):
    updates = []
    params = {"vid": vehicle_id}

    if body.driver_name is not None:
        updates.append("driver_name = :driver")
        params["driver"] = body.driver_name
    if body.vehicle_type is not None:
        updates.append("vehicle_type = :vtype")
        params["vtype"] = body.vehicle_type.upper()
    if body.status is not None:
        updates.append("status = :status")
        params["status"] = body.status

    if not updates:
        raise HTTPException(400, "No fields to update")

    async with async_session() as session:
        result = await session.execute(
            text(f"UPDATE vehicles SET {', '.join(updates)} WHERE vehicle_id = :vid"),
            params
        )
        if result.rowcount == 0:
            raise HTTPException(404, "Vehicle not found")
        await session.commit()
    return {"status": "updated", "vehicle_id": vehicle_id}


@router.delete("/vehicles/{vehicle_id}")
async def delete_vehicle(vehicle_id: str):
    async with async_session() as session:
        # Delete telemetry first (FK dependency)
        await session.execute(
            text("DELETE FROM telemetry WHERE vehicle_id = :vid"),
            {"vid": vehicle_id}
        )
        result = await session.execute(
            text("DELETE FROM vehicles WHERE vehicle_id = :vid"),
            {"vid": vehicle_id}
        )
        if result.rowcount == 0:
            raise HTTPException(404, "Vehicle not found")
        await session.commit()
    return {"status": "deleted", "vehicle_id": vehicle_id}


@router.get("/system-stats")
async def system_stats():
    async with async_session() as session:
        vehicles = await session.execute(text("SELECT COUNT(*) FROM vehicles"))
        telemetry = await session.execute(text("SELECT COUNT(*) FROM telemetry"))
        zones = await session.execute(text("SELECT COUNT(*) FROM zones"))
        jobs = await session.execute(text("SELECT COUNT(*) FROM jobs"))

    return {
        "vehicles": vehicles.scalar(),
        "telemetry_records": telemetry.scalar(),
        "zones": zones.scalar(),
        "jobs": jobs.scalar(),
        "websocket_connections": len(ws_manager.connections),
    }
