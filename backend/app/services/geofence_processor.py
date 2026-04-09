import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session

logger = logging.getLogger(__name__)

# Cache zone polygons in memory for fast lookup
_zone_cache: list[dict] | None = None


async def load_zones():
    global _zone_cache
    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT zone_id, zone_name, zone_type, color,
                       ST_AsGeoJSON(geometry)::json as geojson,
                       ST_AsText(geometry) as wkt
                FROM zones
            """)
        )
        _zone_cache = [dict(r._mapping) for r in result.fetchall()]
    logger.info(f"Loaded {len(_zone_cache)} zones into cache")
    return _zone_cache


def get_cached_zones():
    return _zone_cache or []


async def detect_zone(lat: float, lng: float, session: AsyncSession) -> str | None:
    """Use PostGIS ST_Contains to find which zone a point is in."""
    result = await session.execute(
        text("""
            SELECT zone_id FROM zones
            WHERE ST_Contains(geometry, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326))
            LIMIT 1
        """),
        {"lat": lat, "lng": lng}
    )
    row = result.fetchone()
    return row[0] if row else None
