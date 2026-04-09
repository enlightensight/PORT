from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import async_session


router = APIRouter(prefix="/api/mapping", tags=["mapping-layers"])


@router.get("/lanes")
async def list_lanes_public():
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


@router.get("/grid-cells")
async def list_grid_cells_public():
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
