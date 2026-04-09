from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.config import settings

_ACTIVE_STATUSES = ("issued", "checked_in", "loaded")
_TERMINAL_STATUSES = ("checked_out", "cancelled")
_VALID_STATUSES = set(_ACTIVE_STATUSES + _TERMINAL_STATUSES)
_TRANSITIONS = {
    "issued": {"checked_in", "cancelled"},
    "checked_in": {"loaded", "cancelled"},
    "loaded": {"checked_out", "cancelled"},
    "checked_out": set(),
    "cancelled": set(),
}


def _round_up_to_slot(now: datetime) -> datetime:
    slot_minutes = max(1, settings.gate_slot_duration_minutes)
    minute_bucket = (now.minute // slot_minutes) * slot_minutes
    slot_start = now.replace(minute=minute_bucket, second=0, microsecond=0)
    if slot_start < now:
        slot_start += timedelta(minutes=slot_minutes)
    return slot_start


def _slot_bounds(slot_start: datetime) -> tuple[datetime, datetime]:
    slot_end = slot_start + timedelta(minutes=max(1, settings.gate_slot_duration_minutes))
    return slot_start, slot_end


def _serialize_dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _format_gate_pass(row) -> dict[str, object]:
    return {
        "pass_id": row[0],
        "gate_pass_id": row[0],
        "vehicle_id": row[1],
        "job_id": row[2],
        "container_id": row[3],
        "gate_id": row[4],
        "slot_id": row[5],
        "gate_slot_id": row[5],
        "scheduled_at": row[6],
        "lane_id": row[7],
        "direction": row[8],
        "status": row[9],
        "issued_at": row[10],
        "checked_in_at": row[11],
        "loaded_at": row[12],
        "checked_out_at": row[13],
        "cancelled_at": row[14],
        "notes": row[15],
        "queue_position": row[16],
    }


async def _ensure_vehicle_exists(session, vehicle_id: str) -> None:
    result = await session.execute(
        text("SELECT 1 FROM vehicles WHERE vehicle_id = :vehicle_id"),
        {"vehicle_id": vehicle_id},
    )
    if not result.fetchone():
        raise HTTPException(status_code=404, detail=f"Vehicle {vehicle_id} not found")


async def _ensure_job_exists(session, job_id: str) -> None:
    result = await session.execute(
        text("SELECT 1 FROM jobs WHERE job_id = :job_id"),
        {"job_id": job_id},
    )
    if not result.fetchone():
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")


async def _ensure_slot(
    session,
    gate_id: str,
    requested_start: datetime | None = None,
    slot_id: str | None = None,
) -> tuple[str, datetime, datetime]:
    now = datetime.now(timezone.utc)
    slot_start = requested_start or _round_up_to_slot(now)
    slot_start, slot_end = _slot_bounds(slot_start)
    generated_slot_id = slot_id or f"{gate_id}-{slot_start:%Y%m%d%H%M}"
    await session.execute(
        text(
            """
            INSERT INTO gate_slots (slot_id, gate_id, slot_start, slot_end, capacity, status, notes)
            VALUES (:slot_id, :gate_id, :slot_start, :slot_end, :capacity, :status, :notes)
            ON CONFLICT (slot_id) DO UPDATE SET
                gate_id = EXCLUDED.gate_id,
                slot_start = EXCLUDED.slot_start,
                slot_end = EXCLUDED.slot_end,
                capacity = EXCLUDED.capacity,
                status = EXCLUDED.status
            """
        ),
        {
            "slot_id": generated_slot_id,
            "gate_id": gate_id,
            "slot_start": slot_start,
            "slot_end": slot_end,
            "capacity": 1,
            "status": "planned",
            "notes": None,
        },
    )
    return generated_slot_id, slot_start, slot_end


async def _record_gate_event(
    session,
    pass_id: str,
    gate_id: str,
    event_type: str,
    actor: str | None = None,
    notes: str | None = None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO gate_events (pass_id, gate_id, event_type, event_at, actor, notes)
            VALUES (:pass_id, :gate_id, :event_type, :event_at, :actor, :notes)
            """
        ),
        {
            "pass_id": pass_id,
            "gate_id": gate_id,
            "event_type": event_type,
            "event_at": datetime.now(timezone.utc),
            "actor": actor,
            "notes": notes,
        },
    )


def _parse_dt(value: object | None) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def list_gate_passes(
    limit: int = 100,
    gate_id: str | None = None,
    vehicle_id: str | None = None,
    status: str | None = None,
) -> list[dict[str, object]]:
    from app.core.database import async_session

    async with async_session() as session:
        query = """
            WITH base AS (
                SELECT gp.pass_id, gp.vehicle_id, gp.job_id, gp.container_id, gp.gate_id,
                       gp.slot_id, gs.slot_start::text, gp.lane_id, gp.direction, gp.status,
                       gp.issued_at::text, gp.checked_in_at::text, gp.loaded_at::text,
                       gp.checked_out_at::text, gp.cancelled_at::text, gp.notes
                FROM gate_passes gp
                LEFT JOIN gate_slots gs ON gs.slot_id = gp.slot_id
                WHERE 1 = 1
        """
        params: dict[str, object] = {"limit": limit}
        if gate_id:
            query += " AND gp.gate_id = :gate_id"
            params["gate_id"] = gate_id
        if vehicle_id:
            query += " AND gp.vehicle_id = :vehicle_id"
            params["vehicle_id"] = vehicle_id
        if status:
            query += " AND gp.status = :status"
            params["status"] = status

        query += """
            )
            SELECT base.*,
                   CASE
                     WHEN base.status IN ('issued', 'checked_in', 'loaded')
                     THEN DENSE_RANK() OVER (ORDER BY base.issued_at ASC)
                     ELSE NULL
                   END AS queue_position
            FROM base
            ORDER BY base.issued_at DESC
            LIMIT :limit
        """

        result = await session.execute(text(query), params)
        return [_format_gate_pass(row) for row in result.fetchall()]


def _apply_initial_status(status: str, now: datetime) -> tuple[datetime | None, datetime | None, datetime | None, datetime | None]:
    if status == "checked_in":
        return now, None, None, None
    if status == "loaded":
        return now, now, None, None
    if status == "checked_out":
        return now, now, now, None
    if status == "cancelled":
        return None, None, None, now
    return None, None, None, None


async def create_gate_pass(payload: dict[str, object]) -> dict[str, object]:
    vehicle_id = str(payload["vehicle_id"]).strip()
    job_id = str(payload["job_id"]).strip() if payload.get("job_id") else None
    container_id = str(payload["container_id"]).strip() if payload.get("container_id") else None
    gate_id = str(payload.get("gate_id") or settings.gate_default_gate_id).strip()
    direction = str(payload.get("direction") or "inbound").strip().lower()
    notes = str(payload.get("notes")).strip() if payload.get("notes") else None
    lane_id = str(payload.get("lane_id")).strip() if payload.get("lane_id") else None
    requested_slot_start = payload.get("slot_start") or payload.get("scheduled_at")
    requested_slot_id = payload.get("slot_id") or payload.get("gate_slot_id")
    requested_slot_id = str(requested_slot_id).strip() if requested_slot_id else None
    status = str(payload.get("status") or "issued").strip().lower()

    if direction not in {"inbound", "outbound"}:
        raise HTTPException(status_code=400, detail="direction must be inbound or outbound")
    if status not in _VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Unsupported gate pass status: {status}")

    slot_start_dt = _parse_dt(requested_slot_start)
    now = datetime.now(timezone.utc)
    checked_in_at, loaded_at, checked_out_at, cancelled_at = _apply_initial_status(status, now)
    pass_id = f"GP-{uuid4().hex[:12].upper()}"

    from app.core.database import async_session

    async with async_session() as session:
        await _ensure_vehicle_exists(session, vehicle_id)
        if job_id:
            await _ensure_job_exists(session, job_id)

        slot_id, slot_start, _ = await _ensure_slot(
            session,
            gate_id=gate_id,
            requested_start=slot_start_dt,
            slot_id=requested_slot_id,
        )

        await session.execute(
            text(
                """
                INSERT INTO gate_passes (
                    pass_id, vehicle_id, job_id, container_id, gate_id, slot_id, lane_id,
                    direction, status, issued_at, checked_in_at, loaded_at,
                    checked_out_at, cancelled_at, notes
                )
                VALUES (
                    :pass_id, :vehicle_id, :job_id, :container_id, :gate_id, :slot_id, :lane_id,
                    :direction, :status, :issued_at, :checked_in_at, :loaded_at,
                    :checked_out_at, :cancelled_at, :notes
                )
                """
            ),
            {
                "pass_id": pass_id,
                "vehicle_id": vehicle_id,
                "job_id": job_id,
                "container_id": container_id,
                "gate_id": gate_id,
                "slot_id": slot_id,
                "lane_id": lane_id,
                "direction": direction,
                "status": status,
                "issued_at": now,
                "checked_in_at": checked_in_at,
                "loaded_at": loaded_at,
                "checked_out_at": checked_out_at,
                "cancelled_at": cancelled_at,
                "notes": notes,
            },
        )
        await _record_gate_event(session, pass_id, gate_id, status, notes=notes)
        await session.commit()

    return {
        "pass_id": pass_id,
        "gate_pass_id": pass_id,
        "vehicle_id": vehicle_id,
        "job_id": job_id,
        "container_id": container_id,
        "gate_id": gate_id,
        "slot_id": slot_id,
        "gate_slot_id": slot_id,
        "scheduled_at": slot_start.isoformat(),
        "lane_id": lane_id,
        "direction": direction,
        "status": status,
        "issued_at": now.isoformat(),
        "checked_in_at": _serialize_dt(checked_in_at),
        "loaded_at": _serialize_dt(loaded_at),
        "checked_out_at": _serialize_dt(checked_out_at),
        "cancelled_at": _serialize_dt(cancelled_at),
        "notes": notes,
        "queue_position": None,
    }


async def update_gate_pass_status(
    pass_id: str,
    new_status: str,
    actor: str | None = None,
    notes: str | None = None,
) -> dict[str, object]:
    new_status = new_status.strip().lower()
    if new_status not in _VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Unsupported gate pass status: {new_status}")

    from app.core.database import async_session

    async with async_session() as session:
        result = await session.execute(
            text(
                """
                SELECT pass_id, vehicle_id, job_id, container_id, gate_id, slot_id, lane_id, direction, status,
                       issued_at, checked_in_at, loaded_at, checked_out_at, cancelled_at, notes
                FROM gate_passes
                WHERE pass_id = :pass_id
                """
            ),
            {"pass_id": pass_id},
        )
        row = result.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Gate pass {pass_id} not found")

        current_status = row[8]
        if new_status != current_status and new_status not in _TRANSITIONS[current_status]:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot transition gate pass from {current_status} to {new_status}",
            )

        now = datetime.now(timezone.utc)
        checked_in_at = row[10]
        loaded_at = row[11]
        checked_out_at = row[12]
        cancelled_at = row[13]

        if new_status == "checked_in":
            checked_in_at = checked_in_at or now
        elif new_status == "loaded":
            checked_in_at = checked_in_at or now
            loaded_at = loaded_at or now
        elif new_status == "checked_out":
            checked_in_at = checked_in_at or now
            loaded_at = loaded_at or now
            checked_out_at = checked_out_at or now
        elif new_status == "cancelled":
            cancelled_at = cancelled_at or now

        await session.execute(
            text(
                """
                UPDATE gate_passes
                SET status = :status,
                    checked_in_at = :checked_in_at,
                    loaded_at = :loaded_at,
                    checked_out_at = :checked_out_at,
                    cancelled_at = :cancelled_at,
                    notes = COALESCE(:notes, notes)
                WHERE pass_id = :pass_id
                """
            ),
            {
                "pass_id": pass_id,
                "status": new_status,
                "checked_in_at": checked_in_at,
                "loaded_at": loaded_at,
                "checked_out_at": checked_out_at,
                "cancelled_at": cancelled_at,
                "notes": notes,
            },
        )
        await _record_gate_event(session, pass_id, row[4], new_status, actor=actor, notes=notes)
        await session.commit()

        slot_result = await session.execute(
            text("SELECT slot_start::text FROM gate_slots WHERE slot_id = :slot_id"),
            {"slot_id": row[5]},
        )
        slot_row = slot_result.fetchone()

    return {
        "pass_id": row[0],
        "gate_pass_id": row[0],
        "vehicle_id": row[1],
        "job_id": row[2],
        "container_id": row[3],
        "gate_id": row[4],
        "slot_id": row[5],
        "gate_slot_id": row[5],
        "scheduled_at": slot_row[0] if slot_row else None,
        "lane_id": row[6],
        "direction": row[7],
        "status": new_status,
        "issued_at": _serialize_dt(row[9]),
        "checked_in_at": _serialize_dt(checked_in_at),
        "loaded_at": _serialize_dt(loaded_at),
        "checked_out_at": _serialize_dt(checked_out_at),
        "cancelled_at": _serialize_dt(cancelled_at),
        "notes": notes or row[14],
        "queue_position": None,
    }


async def get_gate_queue_summary(gate_id: str | None = None) -> dict[str, object]:
    params: dict[str, object] = {}
    gate_clause = ""
    if gate_id:
        gate_clause = "AND gp.gate_id = :gate_id"
        params["gate_id"] = gate_id

    from app.core.database import async_session

    async with async_session() as session:
        result = await session.execute(
            text(
                f"""
                SELECT
                    COALESCE(COUNT(*) FILTER (WHERE gp.status = 'issued'), 0) AS issued,
                    COALESCE(COUNT(*) FILTER (WHERE gp.status = 'checked_in'), 0) AS checked_in,
                    COALESCE(COUNT(*) FILTER (WHERE gp.status = 'loaded'), 0) AS loaded,
                    COALESCE(COUNT(*) FILTER (WHERE gp.status = 'checked_out'), 0) AS checked_out,
                    COALESCE(COUNT(*) FILTER (WHERE gp.status = 'cancelled'), 0) AS cancelled,
                    COALESCE(COUNT(*) FILTER (WHERE gp.status IN ('issued', 'checked_in', 'loaded')), 0) AS queue_length,
                    COALESCE(AVG(EXTRACT(EPOCH FROM (gp.checked_in_at - gp.issued_at)) / 60.0)
                        FILTER (WHERE gp.checked_in_at IS NOT NULL), 0) AS avg_wait_min,
                    COALESCE(COUNT(*) FILTER (
                        WHERE gp.checked_out_at >= NOW() - INTERVAL '8 hours'
                    ), 0) AS throughput_8h,
                    COALESCE(AVG(CASE
                        WHEN gp.slot_id IS NOT NULL AND gp.checked_in_at IS NOT NULL AND gs.slot_start IS NOT NULL
                        THEN LEAST(1.0, GREATEST(0.0, 1.0 - ABS(EXTRACT(EPOCH FROM (gp.checked_in_at - gs.slot_start))) / 3600.0))
                        ELSE NULL
                    END), 0) AS slot_adherence
                FROM gate_passes gp
                LEFT JOIN gate_slots gs ON gs.slot_id = gp.slot_id
                WHERE 1 = 1 {gate_clause}
                """
            ),
            params,
        )
        stats = result.fetchone() or (0, 0, 0, 0, 0, 0, 0, 0, 0)

        next_slot_query = """
            SELECT slot_start::text
            FROM gate_slots
            WHERE slot_start >= NOW()
        """
        next_slot_params: dict[str, object] = {}
        if gate_id:
            next_slot_query += " AND gate_id = :gate_id"
            next_slot_params["gate_id"] = gate_id
        next_slot_query += """
            ORDER BY slot_start ASC
            LIMIT 1
        """
        next_slot_result = await session.execute(text(next_slot_query), next_slot_params)
        next_slot_row = next_slot_result.fetchone()

    throughput_8h = int(stats[7] or 0)
    return {
        "gate_id": gate_id or settings.gate_default_gate_id,
        "issued": int(stats[0] or 0),
        "checked_in": int(stats[1] or 0),
        "loaded": int(stats[2] or 0),
        "checked_out": int(stats[3] or 0),
        "cancelled": int(stats[4] or 0),
        "queue_length": int(stats[5] or 0),
        "active_passes": int(stats[5] or 0),
        "avg_wait_min": round(float(stats[6] or 0.0), 1),
        "throughput_8h": throughput_8h,
        "throughput_per_hour": round(throughput_8h / 8.0, 1),
        "slot_adherence_pct": round(float(stats[8] or 0.0) * 100.0, 1),
        "next_slot_start": next_slot_row[0] if next_slot_row else None,
    }


async def list_gate_slots(gate_id: str | None = None, limit: int = 50) -> list[dict[str, object]]:
    from app.core.database import async_session

    async with async_session() as session:
        query = """
            SELECT slot_id, gate_id, slot_start::text, slot_end::text, capacity, status, notes
            FROM gate_slots
            WHERE 1 = 1
        """
        params: dict[str, object] = {"limit": limit}
        if gate_id:
            query += " AND gate_id = :gate_id"
            params["gate_id"] = gate_id
        query += " ORDER BY slot_start DESC LIMIT :limit"
        result = await session.execute(text(query), params)
        return [
            {
                "slot_id": row[0],
                "gate_id": row[1],
                "slot_start": row[2],
                "slot_end": row[3],
                "capacity": row[4],
                "status": row[5],
                "notes": row[6],
            }
            for row in result.fetchall()
        ]
