from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import settings

logger = logging.getLogger(__name__)

_engine_cache: dict[str, AsyncEngine] = {}
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\.]*$")

_JOB_ALIASES: dict[str, tuple[str, ...]] = {
    "job_id": ("job_id", "jobid", "job", "job_no", "jobnumber", "id"),
    "vehicle_id": ("vehicle_id", "vehicleid", "vehicle", "itv", "truck_id", "unit_id"),
    "container_id": ("container_id", "container", "containerno", "container_no", "container_number"),
    "pickup_zone": ("pickup_zone", "pickup", "origin_zone", "source_zone", "load_zone"),
    "drop_zone": ("drop_zone", "drop", "destination_zone", "dest_zone", "unload_zone"),
    "status": ("status", "job_status", "state"),
    "assigned_at": ("assigned_at", "assignment_time", "assigned", "created_at", "created"),
    "started_at": ("started_at", "start_time", "started", "pickup_time"),
    "completed_at": ("completed_at", "completion_time", "completed", "drop_time", "finished_at"),
    "priority": ("priority", "priority_level", "prio"),
}

_STATUS_MAP = {
    "assigned": "assigned",
    "new": "assigned",
    "open": "assigned",
    "planned": "assigned",
    "in_progress": "in_progress",
    "inprogress": "in_progress",
    "in progress": "in_progress",
    "active": "in_progress",
    "completed": "completed",
    "complete": "completed",
    "done": "completed",
    "closed": "completed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "void": "cancelled",
}


class TosAdapterError(RuntimeError):
    """Base error for connector sync failures."""


class TosConnectorNotConfigured(TosAdapterError):
    """Raised when a connector is disabled or missing required config."""


class TosConnectorUnavailable(TosAdapterError):
    """Raised when connector is configured but the source is unreachable/unreadable."""


@dataclass(slots=True)
class NormalizedJob:
    job_id: str
    vehicle_id: str
    container_id: str | None
    pickup_zone: str
    drop_zone: str
    status: str
    assigned_at: datetime
    priority: int = 1
    started_at: datetime | None = None
    completed_at: datetime | None = None
    source: str = "csv"

    def as_db_params(self) -> dict[str, Any]:
        return {
            "jid": self.job_id,
            "vid": self.vehicle_id,
            "cid": self.container_id,
            "pz": self.pickup_zone,
            "dz": self.drop_zone,
            "status": self.status,
            "at": self.assigned_at,
            "st": self.started_at,
            "ct": self.completed_at,
            "pri": self.priority,
        }


def _canonical_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(key).strip().lower())


def _normalize_lookup(record: Mapping[str, Any]) -> dict[str, Any]:
    return {_canonical_key(key): value for key, value in record.items()}


def _first_value(lookup: Mapping[str, Any], aliases: tuple[str, ...]) -> Any:
    for alias in aliases:
        key = _canonical_key(alias)
        if key in lookup and lookup[key] not in (None, ""):
            return lookup[key]
    return None


def _parse_datetime(value: Any, default: datetime | None = None) -> datetime:
    if value in (None, ""):
        if default is None:
            return datetime.now(timezone.utc)
        return default
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)

    text_value = str(value).strip()
    if not text_value:
        if default is None:
            return datetime.now(timezone.utc)
        return default
    if text_value.endswith("Z"):
        text_value = text_value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text_value)
    except ValueError:
        try:
            return datetime.fromtimestamp(float(text_value), tz=timezone.utc)
        except ValueError:
            if default is None:
                raise
            return default
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _normalize_status(value: Any) -> str:
    if value in (None, ""):
        return "assigned"
    raw = str(value).strip().lower().replace("-", "_")
    return _STATUS_MAP.get(raw, _STATUS_MAP.get(raw.replace("_", " "), raw))


def _normalize_priority(value: Any) -> int:
    if value in (None, ""):
        return 1
    try:
        return max(1, int(float(value)))
    except (TypeError, ValueError):
        return 1


def normalize_job_record(record: Mapping[str, Any], source: str = "csv") -> NormalizedJob:
    lookup = _normalize_lookup(record)
    job_id = _first_value(lookup, _JOB_ALIASES["job_id"])
    vehicle_id = _first_value(lookup, _JOB_ALIASES["vehicle_id"])
    pickup_zone = _first_value(lookup, _JOB_ALIASES["pickup_zone"])
    drop_zone = _first_value(lookup, _JOB_ALIASES["drop_zone"])
    if not all([job_id, vehicle_id, pickup_zone, drop_zone]):
        raise ValueError("Job record missing one of: job_id, vehicle_id, pickup_zone, drop_zone")

    assigned_at = _parse_datetime(_first_value(lookup, _JOB_ALIASES["assigned_at"]))
    started_at_value = _first_value(lookup, _JOB_ALIASES["started_at"])
    completed_at_value = _first_value(lookup, _JOB_ALIASES["completed_at"])
    started_at = _parse_datetime(started_at_value, default=None) if started_at_value not in (None, "") else None
    completed_at = _parse_datetime(completed_at_value, default=None) if completed_at_value not in (None, "") else None

    container_id = _first_value(lookup, _JOB_ALIASES["container_id"])
    container_id = str(container_id).strip() if container_id not in (None, "") else None

    return NormalizedJob(
        job_id=str(job_id).strip(),
        vehicle_id=str(vehicle_id).strip(),
        container_id=container_id,
        pickup_zone=str(pickup_zone).strip(),
        drop_zone=str(drop_zone).strip(),
        status=_normalize_status(_first_value(lookup, _JOB_ALIASES["status"])),
        assigned_at=assigned_at,
        priority=_normalize_priority(_first_value(lookup, _JOB_ALIASES["priority"])),
        started_at=started_at,
        completed_at=completed_at,
        source=source,
    )


def parse_csv_jobs(content: bytes) -> list[NormalizedJob]:
    text_content = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text_content))
    jobs: list[NormalizedJob] = []
    for row in reader:
        if not row or not any(str(value).strip() for value in row.values() if value is not None):
            continue
        jobs.append(normalize_job_record(row, source="csv"))
    return jobs


def _mask_config(config: dict[str, Any]) -> dict[str, Any]:
    masked = dict(config)
    for key in ("token", "api_token", "password", "secret", "auth_token"):
        if key in masked and masked[key]:
            masked[key] = "***"
    return masked


def _default_connector_rows() -> list[dict[str, Any]]:
    return [
        {
            "connector_key": settings.tos_csv_connector_key,
            "connector_type": "csv",
            "display_name": "CSV Upload",
            "enabled": True,
            "config_json": {"sync_mode": "manual"},
        },
        {
            "connector_key": settings.tos_api_connector_key,
            "connector_type": "api",
            "display_name": "TOS API",
            "enabled": bool(settings.tos_api_base_url),
            "config_json": {
                "source_url": settings.tos_api_base_url,
                "jobs_path": settings.tos_api_jobs_path,
                "api_token": settings.tos_api_token,
                "sync_mode": "scheduled",
                "poll_interval_minutes": 5,
            },
        },
        {
            "connector_key": settings.tos_db_connector_key,
            "connector_type": "db_view",
            "display_name": "TOS DB View",
            "enabled": bool(settings.tos_db_url and settings.tos_db_view_name),
            "config_json": {
                "db_url": settings.tos_db_url,
                "db_view_name": settings.tos_db_view_name,
                "sync_mode": "scheduled",
                "poll_interval_minutes": 5,
            },
        },
    ]


async def _ensure_connector_catalog(session) -> None:
    now = datetime.now(timezone.utc)
    for connector in _default_connector_rows():
        await session.execute(
            text(
                """
                INSERT INTO tos_connectors (
                    connector_key, connector_type, display_name, enabled, config_json, updated_at
                )
                VALUES (
                    :connector_key, :connector_type, :display_name, :enabled,
                    CAST(:config_json AS jsonb), :updated_at
                )
                ON CONFLICT (connector_key) DO NOTHING
                """
            ),
            {
                "connector_key": connector["connector_key"],
                "connector_type": connector["connector_type"],
                "display_name": connector["display_name"],
                "enabled": connector["enabled"],
                "config_json": json.dumps(connector["config_json"]),
                "updated_at": now,
            },
        )


def _connector_row_to_api(row) -> dict[str, Any]:
    cfg = row[4] if isinstance(row[4], dict) else json.loads(row[4] or "{}")
    return {
        "connector_id": row[0],
        "connector_key": row[0],
        "connector_name": row[2],
        "display_name": row[2],
        "connector_type": row[1],
        "enabled": bool(row[3]),
        "status": row[5] or ("ready" if row[3] else "disabled"),
        "last_sync_status": row[5],
        "last_sync_message": row[6],
        "last_error": row[6],
        "last_sync_at": row[7],
        "source_system": cfg.get("source_system"),
        "source_path": cfg.get("source_path"),
        "source_url": cfg.get("source_url"),
        "sync_mode": cfg.get("sync_mode", "manual"),
        "poll_interval_minutes": cfg.get("poll_interval_minutes"),
        "config": _mask_config(cfg),
    }


async def get_connector_statuses() -> list[dict[str, Any]]:
    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_connector_catalog(session)
        result = await session.execute(
            text(
                """
                SELECT connector_key, connector_type, display_name, enabled,
                       config_json, last_status, last_error, last_sync_at::text
                FROM tos_connectors
                ORDER BY connector_type, connector_key
                """
            )
        )
        return [_connector_row_to_api(row) for row in result.fetchall()]


async def get_connector_status(connector_key: str) -> dict[str, Any] | None:
    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_connector_catalog(session)
        result = await session.execute(
            text(
                """
                SELECT connector_key, connector_type, display_name, enabled,
                       config_json, last_status, last_error, last_sync_at::text
                FROM tos_connectors
                WHERE connector_key = :connector_key
                """
            ),
            {"connector_key": connector_key},
        )
        row = result.fetchone()
        if not row:
            return None
        return _connector_row_to_api(row)


def _make_connector_key(name: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return key or f"connector_{uuid4().hex[:8]}"


async def upsert_connector(payload: dict[str, Any], connector_key: str | None = None) -> dict[str, Any]:
    name = str(payload.get("connector_name") or payload.get("display_name") or "").strip()
    connector_type = str(payload.get("connector_type") or "").strip().lower()
    if not name:
        raise ValueError("connector_name is required")
    if connector_type not in {"csv", "api", "db_view"}:
        raise ValueError("connector_type must be csv, api, or db_view")

    key = connector_key or str(payload.get("connector_id") or payload.get("connector_key") or "").strip()
    if not key:
        key = _make_connector_key(name)

    config_json = payload.get("config") if isinstance(payload.get("config"), dict) else {}
    config_json = dict(config_json)
    for field in ("source_system", "source_path", "source_url", "sync_mode", "poll_interval_minutes"):
        if payload.get(field) is not None:
            config_json[field] = payload.get(field)

    enabled = bool(payload.get("enabled", True))

    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_connector_catalog(session)
        await session.execute(
            text(
                """
                INSERT INTO tos_connectors (
                    connector_key, connector_type, display_name, enabled, config_json, updated_at
                )
                VALUES (
                    :connector_key, :connector_type, :display_name, :enabled,
                    CAST(:config_json AS jsonb), NOW()
                )
                ON CONFLICT (connector_key) DO UPDATE SET
                    connector_type = EXCLUDED.connector_type,
                    display_name = EXCLUDED.display_name,
                    enabled = EXCLUDED.enabled,
                    config_json = EXCLUDED.config_json,
                    updated_at = NOW()
                """
            ),
            {
                "connector_key": key,
                "connector_type": connector_type,
                "display_name": name,
                "enabled": enabled,
                "config_json": json.dumps(config_json),
            },
        )
        await session.commit()

    status = await get_connector_status(key)
    if status is None:
        raise ValueError(f"Failed to persist connector {key}")
    return status


async def _record_sync_run(
    connector_key: str,
    status: str,
    imported_rows: int = 0,
    message: str | None = None,
    summary_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    run_id = f"SYNC-{uuid4().hex[:16].upper()}"
    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_connector_catalog(session)
        await session.execute(
            text(
                """
                INSERT INTO tos_sync_runs (
                    id, connector_key, status, started_at, finished_at,
                    imported_rows, message, summary_json
                )
                VALUES (
                    :id, :connector_key, :status, :started_at, :finished_at,
                    :imported_rows, :message, CAST(:summary_json AS jsonb)
                )
                """
            ),
            {
                "id": run_id,
                "connector_key": connector_key,
                "status": status,
                "started_at": now,
                "finished_at": now,
                "imported_rows": imported_rows,
                "message": message,
                "summary_json": json.dumps(summary_json or {}),
            },
        )
        await session.execute(
            text(
                """
                UPDATE tos_connectors
                SET last_status = :status,
                    last_error = :last_error,
                    last_sync_at = :last_sync_at,
                    updated_at = :updated_at
                WHERE connector_key = :connector_key
                """
            ),
            {
                "connector_key": connector_key,
                "status": status,
                "last_error": message if status != "success" else None,
                "last_sync_at": now,
                "updated_at": now,
            },
        )
        await session.commit()

    return {
        "id": run_id,
        "connector_key": connector_key,
        "status": status,
        "started_at": now.isoformat(),
        "finished_at": now.isoformat(),
        "imported_rows": imported_rows,
        "message": message,
    }


async def persist_normalized_jobs(jobs: list[NormalizedJob]) -> int:
    if not jobs:
        return 0

    from app.core.database import async_session

    async with async_session() as session:
        for job in jobs:
            await session.execute(
                text(
                    """
                    INSERT INTO jobs (
                        job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                        status, assigned_at, started_at, completed_at, priority
                    )
                    VALUES (
                        :jid, :vid, :cid, :pz, :dz, :status,
                        :at, :st, :ct, :pri
                    )
                    ON CONFLICT (job_id) DO UPDATE SET
                        vehicle_id = EXCLUDED.vehicle_id,
                        container_id = COALESCE(EXCLUDED.container_id, jobs.container_id),
                        pickup_zone = EXCLUDED.pickup_zone,
                        drop_zone = EXCLUDED.drop_zone,
                        status = EXCLUDED.status,
                        assigned_at = COALESCE(EXCLUDED.assigned_at, jobs.assigned_at),
                        started_at = COALESCE(EXCLUDED.started_at, jobs.started_at),
                        completed_at = COALESCE(EXCLUDED.completed_at, jobs.completed_at),
                        priority = EXCLUDED.priority
                    """
                ),
                job.as_db_params(),
            )
        await session.commit()
    return len(jobs)


async def import_csv_jobs(content: bytes, filename: str | None = None) -> dict[str, Any]:
    jobs = parse_csv_jobs(content)
    imported = await persist_normalized_jobs(jobs)
    await _record_sync_run(
        settings.tos_csv_connector_key,
        "success",
        imported_rows=imported,
        message=f"Imported {imported} jobs from {filename or 'CSV upload'}",
        summary_json={"source": "csv", "filename": filename, "rows": imported},
    )
    return {
        "connector_key": settings.tos_csv_connector_key,
        "status": "success",
        "imported": imported,
    }


def _get_or_create_engine(database_url: str) -> AsyncEngine:
    engine = _engine_cache.get(database_url)
    if engine is None:
        engine = create_async_engine(database_url, echo=False, pool_pre_ping=True)
        _engine_cache[database_url] = engine
    return engine


def _fetch_json_from_api(url: str, token: str | None) -> Any:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read().decode("utf-8")
    return json.loads(payload)


async def sync_jobs_from_api(connector_key: str, config: dict[str, Any]) -> dict[str, Any]:
    base_url = config.get("source_url") or settings.tos_api_base_url
    if not base_url:
        raise TosConnectorNotConfigured("TOS API connector missing source_url")
    jobs_path = config.get("jobs_path") or settings.tos_api_jobs_path
    token = config.get("api_token") or settings.tos_api_token
    url = str(base_url).rstrip("/") + "/" + str(jobs_path).lstrip("/")

    try:
        payload = await asyncio.to_thread(_fetch_json_from_api, url, token)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        raise TosConnectorUnavailable(f"TOS API connector is unavailable: {exc}") from exc

    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = payload.get("jobs") or payload.get("data") or payload.get("items") or payload.get("rows") or []
        if not isinstance(records, list):
            records = [payload]
    else:
        raise TosConnectorUnavailable("TOS API connector returned unsupported payload")

    jobs = [normalize_job_record(record, source="api") for record in records]
    imported = await persist_normalized_jobs(jobs)
    await _record_sync_run(
        connector_key,
        "success",
        imported_rows=imported,
        message=f"Imported {imported} jobs from API connector",
        summary_json={"source": "api", "rows": imported, "endpoint": url},
    )
    return {"connector_key": connector_key, "status": "success", "imported": imported, "endpoint": url}


async def sync_jobs_from_db_view(connector_key: str, config: dict[str, Any]) -> dict[str, Any]:
    db_url = config.get("db_url") or settings.tos_db_url
    view_name = config.get("db_view_name") or settings.tos_db_view_name
    if not db_url or not view_name:
        raise TosConnectorNotConfigured("TOS DB connector requires db_url and db_view_name")
    if not _IDENTIFIER_RE.match(str(view_name)):
        raise TosConnectorNotConfigured("Invalid db_view_name")

    engine = _get_or_create_engine(str(db_url))
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text(f"SELECT * FROM {view_name}"))
            records = list(result.mappings().all())
    except Exception as exc:
        raise TosConnectorUnavailable(f"TOS DB connector is unavailable: {exc}") from exc

    jobs = [normalize_job_record(record, source="db_view") for record in records]
    imported = await persist_normalized_jobs(jobs)
    await _record_sync_run(
        connector_key,
        "success",
        imported_rows=imported,
        message=f"Imported {imported} jobs from DB view connector",
        summary_json={"source": "db_view", "rows": imported, "view_name": view_name},
    )
    return {"connector_key": connector_key, "status": "success", "imported": imported, "view_name": view_name}


async def sync_connector(connector_key: str) -> dict[str, Any]:
    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_connector_catalog(session)
        result = await session.execute(
            text(
                """
                SELECT connector_key, connector_type, enabled, config_json
                FROM tos_connectors
                WHERE connector_key = :connector_key
                """
            ),
            {"connector_key": connector_key},
        )
        row = result.fetchone()

    if not row:
        raise TosConnectorNotConfigured(f"Unknown connector key: {connector_key}")
    if not row[2]:
        raise TosConnectorNotConfigured(f"Connector {connector_key} is disabled")

    connector_type = row[1]
    config = row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")

    if connector_type == "csv":
        raise TosConnectorNotConfigured("CSV connector requires upload via /api/tos/connectors/csv/import")
    if connector_type == "api":
        return await sync_jobs_from_api(connector_key, config)
    if connector_type == "db_view":
        return await sync_jobs_from_db_view(connector_key, config)
    raise TosConnectorNotConfigured(f"Unsupported connector_type: {connector_type}")


async def list_sync_runs(limit: int = 20, connector_key: str | None = None) -> list[dict[str, Any]]:
    from app.core.database import async_session

    async with async_session() as session:
        query = """
            SELECT id::text, connector_key, status, started_at::text, finished_at::text,
                   imported_rows, message
            FROM tos_sync_runs
        """
        params: dict[str, Any] = {"limit": limit}
        if connector_key:
            query += " WHERE connector_key = :connector_key"
            params["connector_key"] = connector_key
        query += " ORDER BY started_at DESC LIMIT :limit"
        result = await session.execute(text(query), params)
        return [
            {
                "id": row[0],
                "connector_key": row[1],
                "status": row[2],
                "started_at": row[3],
                "finished_at": row[4],
                "imported_rows": row[5],
                "message": row[6],
            }
            for row in result.fetchall()
        ]
