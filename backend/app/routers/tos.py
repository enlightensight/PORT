from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.schemas.schemas import TosConnectorOut, TosSyncRunOut
from app.services.tos_adapter import (
    TosConnectorNotConfigured,
    TosConnectorUnavailable,
    get_connector_status,
    get_connector_statuses,
    import_csv_jobs,
    list_sync_runs,
    sync_connector,
    upsert_connector,
)

router = APIRouter(prefix="/api/tos", tags=["tos"])


class ConnectorUpsertRequest(BaseModel):
    connector_name: str
    connector_type: str
    enabled: bool = True
    source_system: str | None = None
    source_path: str | None = None
    source_url: str | None = None
    sync_mode: str | None = None
    poll_interval_minutes: int | None = None
    config: dict[str, Any] = {}


@router.get("/connectors")
async def list_connectors() -> list[TosConnectorOut]:
    """Return configured connector catalog used by admin UI."""
    return await get_connector_statuses()


@router.get("/connectors/{connector_key}")
async def get_connector(connector_key: str) -> TosConnectorOut:
    connector = await get_connector_status(connector_key)
    if not connector:
        raise HTTPException(status_code=404, detail=f"Connector {connector_key} not found")
    return connector


@router.post("/connectors")
async def create_connector(body: ConnectorUpsertRequest):
    try:
        return await upsert_connector(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/connectors/{connector_key}")
async def update_connector(connector_key: str, body: ConnectorUpsertRequest):
    try:
        return await upsert_connector(body.model_dump(), connector_key=connector_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/connectors/{connector_key}/sync")
async def sync_connector_endpoint(connector_key: str):
    try:
        return await sync_connector(connector_key)
    except TosConnectorNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TosConnectorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/connectors/csv/import")
async def import_csv_connector(file: UploadFile = File(...)):
    content = await file.read()
    try:
        return await import_csv_jobs(content, filename=file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sync-runs")
async def get_sync_runs(limit: int = 20, connector_key: str | None = None) -> list[TosSyncRunOut]:
    return await list_sync_runs(limit=limit, connector_key=connector_key)
