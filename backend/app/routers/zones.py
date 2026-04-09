import json
from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import async_session

router = APIRouter(prefix="/api/zones", tags=["zones"])


@router.get("")
async def list_zones():
    """Get all port zones with GeoJSON geometry."""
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
