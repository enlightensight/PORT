from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings


@dataclass(slots=True)
class MapMatchResult:
    lane_id: str | None
    grid_cell_id: str | None
    lane_distance_m: float | None
    map_confidence: float
    snapped_latitude: float | None = None
    snapped_longitude: float | None = None

    def as_dict(self) -> dict[str, str | float | None]:
        return {
            "lane_id": self.lane_id,
            "grid_cell_id": self.grid_cell_id,
            "lane_distance_m": self.lane_distance_m,
            "map_confidence": self.map_confidence,
            "snapped_latitude": self.snapped_latitude,
            "snapped_longitude": self.snapped_longitude,
        }


def _point_expr() -> str:
    return "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)"


def _clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def _heading_delta(a: float, b: float) -> float:
    diff = abs(a - b) % 360.0
    return min(diff, 360.0 - diff)


def _lane_heading_score(vehicle_heading: float | None, lane_bearing: float | None, one_way: bool) -> float:
    if vehicle_heading is None or lane_bearing is None:
        return 0.0

    forward_delta = _heading_delta(vehicle_heading, lane_bearing)
    if one_way:
        # Penalize wrong-way direction on one-way lanes.
        score = 1.0 - (forward_delta / 180.0)
        return _clamp(score) * 0.2

    reverse_bearing = (lane_bearing + 180.0) % 360.0
    bidirectional_delta = min(forward_delta, _heading_delta(vehicle_heading, reverse_bearing))
    score = 1.0 - (bidirectional_delta / 180.0)
    return _clamp(score) * 0.15


def compute_display_position(
    raw_latitude: float,
    raw_longitude: float,
    match: MapMatchResult,
    snap_threshold_m: float,
) -> tuple[float, float, bool]:
    if (
        snap_threshold_m > 0
        and match.lane_distance_m is not None
        and match.lane_distance_m <= snap_threshold_m
        and match.snapped_latitude is not None
        and match.snapped_longitude is not None
    ):
        return match.snapped_latitude, match.snapped_longitude, True
    return raw_latitude, raw_longitude, False


async def match_map_context(lat: float, lng: float, session: AsyncSession) -> MapMatchResult:
    """Match a telemetry point to the nearest terminal lane and enclosing grid cell.

    The lane lookup prefers the nearest lane geometry and converts the line distance to meters.
    Grid matching first tries containment, then falls back to a nearby cell if the point is
    just outside the polygon boundary so live telemetry still gets a useful operational label.
    """

    return await _match_map_context_internal(
        lat=lat,
        lng=lng,
        session=session,
        previous_lane_id=None,
        heading=None,
    )


async def match_map_context_with_history(
    lat: float,
    lng: float,
    session: AsyncSession,
    previous_lane_id: str | None,
    heading: float | None,
) -> MapMatchResult:
    return await _match_map_context_internal(
        lat=lat,
        lng=lng,
        session=session,
        previous_lane_id=previous_lane_id,
        heading=heading,
    )


async def _match_map_context_internal(
    lat: float,
    lng: float,
    session: AsyncSession,
    previous_lane_id: str | None,
    heading: float | None,
) -> MapMatchResult:
    params = {"lat": lat, "lng": lng}
    point_expr = _point_expr()

    try:
        lane_result = await session.execute(
            text(
                f"""
                SELECT lane_id,
                       one_way,
                       DEGREES(ST_Azimuth(ST_StartPoint(geometry), ST_EndPoint(geometry))) AS lane_bearing,
                       ST_Distance(geometry::geography, {point_expr}::geography) AS distance_m,
                       ST_Y(ST_ClosestPoint(geometry, {point_expr})) AS snapped_lat,
                       ST_X(ST_ClosestPoint(geometry, {point_expr})) AS snapped_lng
                FROM terminal_lanes
                ORDER BY geometry <-> {point_expr}
                LIMIT 5
                """
            ),
            params,
        )
    except Exception:
        return MapMatchResult(lane_id=None, grid_cell_id=None, lane_distance_m=None, map_confidence=0.0)
    lane_rows = lane_result.fetchall()

    lane_id = None
    lane_distance_m = None
    snapped_latitude = None
    snapped_longitude = None

    if lane_rows:
        best_row = None
        best_score = -1.0
        max_distance = max(settings.map_match_lane_distance_m, 1.0)
        for row in lane_rows:
            candidate_lane_id = row[0]
            one_way = bool(row[1]) if row[1] is not None else False
            lane_bearing = float(row[2]) if row[2] is not None else None
            distance_m = float(row[3]) if row[3] is not None else None
            distance_score = 0.0
            if distance_m is not None:
                distance_score = _clamp(1.0 - (distance_m / max_distance))

            continuity_bonus = 0.15 if previous_lane_id and candidate_lane_id == previous_lane_id else 0.0
            heading_bonus = _lane_heading_score(heading, lane_bearing, one_way=one_way)
            score = distance_score + continuity_bonus + heading_bonus
            if score > best_score:
                best_score = score
                best_row = row

        if best_row is not None:
            lane_id = best_row[0]
            lane_distance_m = float(best_row[3]) if best_row[3] is not None else None
            snapped_latitude = float(best_row[4]) if best_row[4] is not None else None
            snapped_longitude = float(best_row[5]) if best_row[5] is not None else None

    grid_cell_id = None
    grid_exact = False
    try:
        grid_result = await session.execute(
            text(
                f"""
                SELECT grid_cell_id
                FROM yard_grid_cells
                WHERE ST_Contains(geometry, {point_expr})
                LIMIT 1
                """
            ),
            params,
        )
        grid_row = grid_result.fetchone()
        grid_cell_id = grid_row[0] if grid_row else None
        grid_exact = grid_cell_id is not None

        if not grid_exact:
            fallback_result = await session.execute(
                text(
                    f"""
                    SELECT grid_cell_id,
                           ST_Distance(geometry::geography, {point_expr}::geography) AS distance_m
                    FROM yard_grid_cells
                    ORDER BY geometry <-> {point_expr}
                    LIMIT 1
                    """
                ),
                params,
            )
            fallback_row = fallback_result.fetchone()
            if fallback_row and fallback_row[1] is not None:
                fallback_distance = float(fallback_row[1])
                if fallback_distance <= settings.map_match_grid_fallback_m:
                    grid_cell_id = fallback_row[0]
                    grid_exact = False
    except Exception:
        grid_cell_id = None
        grid_exact = False

    lane_score = 0.0
    if lane_distance_m is not None and settings.map_match_lane_distance_m > 0:
        lane_score = _clamp(1.0 - (lane_distance_m / settings.map_match_lane_distance_m))

    grid_score = 0.0
    if grid_cell_id:
        grid_score = 0.6 if grid_exact else 0.35

    confidence = lane_score
    if grid_score:
        confidence = max(confidence, grid_score)
        if lane_score:
            confidence = min(1.0, confidence + (0.2 if grid_exact else 0.1))

    return MapMatchResult(
        lane_id=lane_id,
        grid_cell_id=grid_cell_id,
        lane_distance_m=lane_distance_m,
        map_confidence=round(_clamp(confidence), 3),
        snapped_latitude=snapped_latitude,
        snapped_longitude=snapped_longitude,
    )
