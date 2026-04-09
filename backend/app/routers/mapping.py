from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.config import settings
from app.core.database import async_session
from app.services.mapping_tools import generate_grid_cells_for_zone, simplify_trace_points


router = APIRouter(prefix="/api/admin/mapping", tags=["mapping"])


def _assert_admin_key(admin_key: str | None) -> None:
    if not admin_key or admin_key != settings.admin_mapping_key:
        raise HTTPException(status_code=401, detail="Invalid admin mapping key")


def _line_wkt(points: list[list[float]]) -> str:
    if len(points) < 2:
        raise HTTPException(status_code=400, detail="Lane requires at least 2 points")
    coords = ", ".join(f"{lng} {lat}" for lng, lat in points)
    return f"LINESTRING({coords})"


def _polygon_wkt(points: list[list[float]]) -> str:
    if len(points) < 3:
        raise HTTPException(status_code=400, detail="Grid cell requires at least 3 points")
    ring = [[float(p[0]), float(p[1])] for p in points]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    coords = ", ".join(f"{lng} {lat}" for lng, lat in ring)
    return f"POLYGON(({coords}))"


class LaneUpsert(BaseModel):
    lane_id: str = Field(min_length=1, max_length=50)
    lane_name: str | None = Field(default=None, max_length=100)
    lane_type: str = Field(default="road", max_length=30)
    one_way: bool = False
    speed_limit_kmh: int | None = Field(default=20, ge=1, le=120)
    coordinates: list[list[float]]


class GridCellUpsert(BaseModel):
    grid_cell_id: str = Field(min_length=1, max_length=50)
    zone_id: str | None = Field(default=None, max_length=30)
    block_code: str | None = Field(default=None, max_length=20)
    row_code: str | None = Field(default=None, max_length=20)
    bay_code: str | None = Field(default=None, max_length=20)
    coordinates: list[list[float]]


class ZoneUpsert(BaseModel):
    zone_id: str = Field(min_length=1, max_length=50)
    zone_name: str | None = Field(default=None, max_length=100)
    zone_type: str = Field(default="yard", max_length=30)
    color: str = Field(default="#3b82f6", max_length=20)
    coordinates: list[list[float]]


class LaneFromTraceRequest(BaseModel):
    lane_id: str = Field(min_length=1, max_length=50)
    lane_name: str | None = Field(default=None, max_length=100)
    lane_type: str = Field(default="road", max_length=30)
    one_way: bool = False
    speed_limit_kmh: int | None = Field(default=20, ge=1, le=120)
    vehicle_id: str = Field(min_length=1, max_length=20)
    lookback_minutes: int = Field(default=30, ge=1, le=720)
    min_speed_kmh: float = Field(default=2.0, ge=0.0, le=120.0)
    simplify_m: float = Field(default=4.0, ge=0.1, le=50.0)
    smooth_window: int = Field(default=3, ge=1, le=11)


class AutoGridRequest(BaseModel):
    zone_id: str = Field(min_length=1, max_length=30)
    block_code: str = Field(default="A", min_length=1, max_length=20)
    rows: int = Field(default=8, ge=1, le=60)
    bays: int = Field(default=20, ge=1, le=200)
    clear_existing_block: bool = True
    min_coverage_ratio: float = Field(default=0.4, ge=0.1, le=1.0)


def _trace_to_points(rows: list[tuple]) -> list[tuple[float, float]]:
    return [(float(r[0]), float(r[1])) for r in rows if r[0] is not None and r[1] is not None]


async def _load_vehicle_trace(
    vehicle_id: str,
    lookback_minutes: int,
    min_speed_kmh: float,
) -> list[tuple[float, float]]:
    async with async_session() as session:
        result = await session.execute(
            text(
                """
                SELECT longitude, latitude
                FROM telemetry
                WHERE vehicle_id = :vehicle_id
                  AND time >= :start_time
                  AND speed >= :min_speed
                ORDER BY time
                LIMIT 10000
                """
            ),
            {
                "vehicle_id": vehicle_id,
                "start_time": datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes),
                "min_speed": min_speed_kmh,
            },
        )
        rows = result.fetchall()
    return _trace_to_points(rows)


@router.get("/lanes")
async def list_lanes(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text(
                """
                SELECT lane_id, lane_name, lane_type, one_way, speed_limit_kmh,
                       ST_AsGeoJSON(geometry)::json
                FROM terminal_lanes
                ORDER BY lane_id
                """
            )
        )
        return [
            {
                "lane_id": row[0],
                "lane_name": row[1],
                "lane_type": row[2],
                "one_way": bool(row[3]),
                "speed_limit_kmh": row[4],
                "coordinates": row[5]["coordinates"],
            }
            for row in result.fetchall()
        ]


@router.post("/lanes")
async def upsert_lane(
    body: LaneUpsert,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    wkt = _line_wkt(body.coordinates)
    async with async_session() as session:
        await session.execute(
            text(
                """
                INSERT INTO terminal_lanes (
                    lane_id, lane_name, lane_type, one_way, speed_limit_kmh, geometry
                )
                VALUES (
                    :lane_id, :lane_name, :lane_type, :one_way, :speed_limit_kmh,
                    ST_GeomFromText(:wkt, 4326)
                )
                ON CONFLICT (lane_id) DO UPDATE SET
                    lane_name = EXCLUDED.lane_name,
                    lane_type = EXCLUDED.lane_type,
                    one_way = EXCLUDED.one_way,
                    speed_limit_kmh = EXCLUDED.speed_limit_kmh,
                    geometry = EXCLUDED.geometry
                """
            ),
            {
                "lane_id": body.lane_id.strip(),
                "lane_name": body.lane_name.strip() if body.lane_name else None,
                "lane_type": body.lane_type.strip() or "road",
                "one_way": body.one_way,
                "speed_limit_kmh": body.speed_limit_kmh,
                "wkt": wkt,
            },
        )
        await session.commit()
    return {"status": "ok", "lane_id": body.lane_id}


@router.delete("/lanes/{lane_id}")
async def delete_lane(
    lane_id: str,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text("DELETE FROM terminal_lanes WHERE lane_id = :lane_id"),
            {"lane_id": lane_id},
        )
        await session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Lane not found")
    return {"status": "deleted", "lane_id": lane_id}


@router.get("/zones")
async def list_admin_zones(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT zone_id, zone_name, zone_type, color,
                       ST_AsGeoJSON(geometry)::json as geojson
                FROM zones
                ORDER BY zone_id
            """)
        )
        zones = []
        for r in result.fetchall():
            geojson = r[4]
            zones.append({
                "zone_id": r[0],
                "zone_name": r[1],
                "zone_type": r[2],
                "color": r[3],
                "coordinates": geojson["coordinates"][0],
            })
    return zones


@router.post("/zones")
async def upsert_zone(
    body: ZoneUpsert,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    wkt = _polygon_wkt(body.coordinates)
    async with async_session() as session:
        await session.execute(
            text("""
                INSERT INTO zones (zone_id, zone_name, zone_type, color, geometry)
                VALUES (:zone_id, :zone_name, :zone_type, :color, ST_GeomFromText(:wkt, 4326))
                ON CONFLICT (zone_id) DO UPDATE SET
                    zone_name = EXCLUDED.zone_name,
                    zone_type = EXCLUDED.zone_type,
                    color = EXCLUDED.color,
                    geometry = EXCLUDED.geometry
            """),
            {
                "zone_id": body.zone_id.strip(),
                "zone_name": body.zone_name.strip() if body.zone_name else None,
                "zone_type": body.zone_type.strip() or "yard",
                "color": body.color.strip() or "#3b82f6",
                "wkt": wkt,
            },
        )
        await session.commit()
    return {"status": "ok", "zone_id": body.zone_id}


@router.delete("/zones/{zone_id}")
async def delete_zone(
    zone_id: str,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text("DELETE FROM zones WHERE zone_id = :zone_id"),
            {"zone_id": zone_id},
        )
        await session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Zone not found")
    return {"status": "deleted", "zone_id": zone_id}


@router.get("/trace/{vehicle_id}")
async def get_vehicle_trace(
    vehicle_id: str,
    lookback_minutes: int = 30,
    min_speed_kmh: float = 2.0,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    points = await _load_vehicle_trace(
        vehicle_id=vehicle_id,
        lookback_minutes=max(1, min(lookback_minutes, 720)),
        min_speed_kmh=max(0.0, min(min_speed_kmh, 120.0)),
    )
    return {"vehicle_id": vehicle_id, "count": len(points), "coordinates": [[p[0], p[1]] for p in points]}


@router.post("/lanes/from-trace")
async def upsert_lane_from_trace(
    body: LaneFromTraceRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    points = await _load_vehicle_trace(
        vehicle_id=body.vehicle_id.strip(),
        lookback_minutes=body.lookback_minutes,
        min_speed_kmh=body.min_speed_kmh,
    )
    if len(points) < 2:
        raise HTTPException(status_code=400, detail="Not enough telemetry points for trace-based lane generation")

    simplified = simplify_trace_points(
        points=points,
        simplify_m=body.simplify_m,
        smooth_window=body.smooth_window,
    )
    if len(simplified) < 2:
        raise HTTPException(status_code=400, detail="Trace simplification produced insufficient points")

    wkt = _line_wkt([[p[0], p[1]] for p in simplified])
    async with async_session() as session:
        await session.execute(
            text(
                """
                INSERT INTO terminal_lanes (
                    lane_id, lane_name, lane_type, one_way, speed_limit_kmh, geometry
                )
                VALUES (
                    :lane_id, :lane_name, :lane_type, :one_way, :speed_limit_kmh,
                    ST_GeomFromText(:wkt, 4326)
                )
                ON CONFLICT (lane_id) DO UPDATE SET
                    lane_name = EXCLUDED.lane_name,
                    lane_type = EXCLUDED.lane_type,
                    one_way = EXCLUDED.one_way,
                    speed_limit_kmh = EXCLUDED.speed_limit_kmh,
                    geometry = EXCLUDED.geometry
                """
            ),
            {
                "lane_id": body.lane_id.strip(),
                "lane_name": body.lane_name.strip() if body.lane_name else None,
                "lane_type": body.lane_type.strip() or "road",
                "one_way": body.one_way,
                "speed_limit_kmh": body.speed_limit_kmh,
                "wkt": wkt,
            },
        )
        await session.commit()

    return {
        "status": "ok",
        "lane_id": body.lane_id,
        "source_vehicle_id": body.vehicle_id,
        "source_points": len(points),
        "saved_points": len(simplified),
    }


@router.get("/snap-quality")
async def get_snap_quality(
    lookback_minutes: int = 30,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    lookback = max(1, min(lookback_minutes, 1440))
    async with async_session() as session:
        result = await session.execute(
            text(
                """
                SELECT COUNT(*) AS total_points,
                       COUNT(lane_id) AS matched_points,
                       AVG(lane_distance_m) AS avg_lane_distance_m,
                       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY lane_distance_m) AS p50_lane_distance_m,
                       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY lane_distance_m) AS p90_lane_distance_m,
                       SUM(CASE WHEN lane_distance_m <= 10 THEN 1 ELSE 0 END) AS within_10m
                FROM telemetry
                WHERE time >= :start_time
                """
            ),
            {"start_time": datetime.now(timezone.utc) - timedelta(minutes=lookback)},
        )
        row = result.fetchone()

    total_points = int(row[0] or 0)
    matched_points = int(row[1] or 0)
    within_10m = int(row[5] or 0)
    match_ratio = (matched_points / total_points) if total_points else 0.0
    within_10m_ratio = (within_10m / matched_points) if matched_points else 0.0

    return {
        "lookback_minutes": lookback,
        "total_points": total_points,
        "matched_points": matched_points,
        "match_ratio": round(match_ratio, 4),
        "avg_lane_distance_m": float(row[2]) if row[2] is not None else None,
        "p50_lane_distance_m": float(row[3]) if row[3] is not None else None,
        "p90_lane_distance_m": float(row[4]) if row[4] is not None else None,
        "within_10m": within_10m,
        "within_10m_ratio": round(within_10m_ratio, 4),
    }


@router.get("/grid-cells")
async def list_grid_cells(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text(
                """
                SELECT grid_cell_id, zone_id, block_code, row_code, bay_code,
                       ST_AsGeoJSON(geometry)::json
                FROM yard_grid_cells
                ORDER BY grid_cell_id
                """
            )
        )
        return [
            {
                "grid_cell_id": row[0],
                "zone_id": row[1],
                "block_code": row[2],
                "row_code": row[3],
                "bay_code": row[4],
                "coordinates": row[5]["coordinates"][0],
            }
            for row in result.fetchall()
        ]


@router.post("/grid-cells")
async def upsert_grid_cell(
    body: GridCellUpsert,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    wkt = _polygon_wkt(body.coordinates)
    async with async_session() as session:
        await session.execute(
            text(
                """
                INSERT INTO yard_grid_cells (
                    grid_cell_id, zone_id, block_code, row_code, bay_code, geometry
                )
                VALUES (
                    :grid_cell_id, :zone_id, :block_code, :row_code, :bay_code,
                    ST_GeomFromText(:wkt, 4326)
                )
                ON CONFLICT (grid_cell_id) DO UPDATE SET
                    zone_id = EXCLUDED.zone_id,
                    block_code = EXCLUDED.block_code,
                    row_code = EXCLUDED.row_code,
                    bay_code = EXCLUDED.bay_code,
                    geometry = EXCLUDED.geometry
                """
            ),
            {
                "grid_cell_id": body.grid_cell_id.strip(),
                "zone_id": body.zone_id.strip() if body.zone_id else None,
                "block_code": body.block_code.strip() if body.block_code else None,
                "row_code": body.row_code.strip() if body.row_code else None,
                "bay_code": body.bay_code.strip() if body.bay_code else None,
                "wkt": wkt,
            },
        )
        await session.commit()
    return {"status": "ok", "grid_cell_id": body.grid_cell_id}


@router.post("/grid-cells/generate")
async def generate_grid_cells(
    body: AutoGridRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        zone_result = await session.execute(
            text(
                """
                SELECT ST_AsGeoJSON(geometry)::json
                FROM zones
                WHERE zone_id = :zone_id
                """
            ),
            {"zone_id": body.zone_id.strip()},
        )
        zone_row = zone_result.fetchone()
        if not zone_row:
            raise HTTPException(status_code=404, detail="Zone not found")

        zone_geojson = zone_row[0]
        coordinates = zone_geojson.get("coordinates", [])
        if not coordinates or not coordinates[0]:
            raise HTTPException(status_code=400, detail="Zone geometry is not a valid polygon")
        cells = generate_grid_cells_for_zone(
            zone_id=body.zone_id.strip(),
            block_code=body.block_code.strip().upper(),
            zone_coordinates=coordinates[0],
            rows=body.rows,
            bays=body.bays,
            min_coverage_ratio=body.min_coverage_ratio,
        )
        if not cells:
            raise HTTPException(status_code=400, detail="No grid cells generated for this zone geometry")

        if body.clear_existing_block:
            await session.execute(
                text(
                    """
                    DELETE FROM yard_grid_cells
                    WHERE zone_id = :zone_id
                      AND block_code = :block_code
                    """
                ),
                {"zone_id": body.zone_id.strip(), "block_code": body.block_code.strip().upper()},
            )

        for cell in cells:
            wkt = _polygon_wkt(cell.coordinates)
            await session.execute(
                text(
                    """
                    INSERT INTO yard_grid_cells (
                        grid_cell_id, zone_id, block_code, row_code, bay_code, geometry
                    )
                    VALUES (
                        :grid_cell_id, :zone_id, :block_code, :row_code, :bay_code,
                        ST_GeomFromText(:wkt, 4326)
                    )
                    ON CONFLICT (grid_cell_id) DO UPDATE SET
                        zone_id = EXCLUDED.zone_id,
                        block_code = EXCLUDED.block_code,
                        row_code = EXCLUDED.row_code,
                        bay_code = EXCLUDED.bay_code,
                        geometry = EXCLUDED.geometry
                    """
                ),
                {
                    "grid_cell_id": cell.grid_cell_id,
                    "zone_id": cell.zone_id,
                    "block_code": cell.block_code,
                    "row_code": cell.row_code,
                    "bay_code": cell.bay_code,
                    "wkt": wkt,
                },
            )

        await session.commit()

    return {
        "status": "ok",
        "zone_id": body.zone_id,
        "block_code": body.block_code.upper(),
        "generated_count": len(cells),
    }


@router.delete("/grid-cells/{grid_cell_id}")
async def delete_grid_cell(
    grid_cell_id: str,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    _assert_admin_key(x_admin_key)
    async with async_session() as session:
        result = await session.execute(
            text("DELETE FROM yard_grid_cells WHERE grid_cell_id = :grid_cell_id"),
            {"grid_cell_id": grid_cell_id},
        )
        await session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Grid cell not found")
    return {"status": "deleted", "grid_cell_id": grid_cell_id}
