import asyncio

from app.services.map_matching import (
    MapMatchResult,
    compute_display_position,
    match_map_context,
    match_map_context_with_history,
)


class _FailingSession:
    async def execute(self, *_args, **_kwargs):
        raise RuntimeError("table missing")


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _LaneChoiceSession:
    async def execute(self, stmt, *_args, **_kwargs):
        sql = str(stmt)
        if "FROM terminal_lanes" in sql:
            # lane_id, one_way, lane_bearing, distance_m, snapped_lat, snapped_lng
            return _Result(
                [
                    ("LANE-NEW", False, 110.0, 7.0, 18.9553, 72.9523),
                    ("LANE-PREV", False, 92.0, 12.0, 18.9551, 72.9521),
                ]
            )
        if "WHERE ST_Contains" in sql:
            return _Result([])
        if "FROM yard_grid_cells" in sql:
            return _Result([])
        return _Result([])


def test_map_match_result_as_dict():
    result = MapMatchResult(
        lane_id="LANE-01",
        grid_cell_id="C4-R2-B1",
        lane_distance_m=4.2,
        map_confidence=0.91,
    )
    payload = result.as_dict()

    assert payload["lane_id"] == "LANE-01"
    assert payload["grid_cell_id"] == "C4-R2-B1"
    assert payload["lane_distance_m"] == 4.2
    assert payload["map_confidence"] == 0.91


def test_match_map_context_handles_missing_tables():
    result = asyncio.run(match_map_context(18.955, 72.952, _FailingSession()))

    assert result.lane_id is None
    assert result.grid_cell_id is None
    assert result.lane_distance_m is None
    assert result.map_confidence == 0.0


def test_compute_display_position_uses_snapped_point_within_threshold():
    match = MapMatchResult(
        lane_id="LANE-01",
        grid_cell_id=None,
        lane_distance_m=8.0,
        map_confidence=0.8,
        snapped_latitude=18.9555,
        snapped_longitude=72.9525,
    )

    lat, lng, snapped = compute_display_position(
        raw_latitude=18.9554,
        raw_longitude=72.9524,
        match=match,
        snap_threshold_m=30.0,
    )

    assert snapped is True
    assert lat == 18.9555
    assert lng == 72.9525


def test_compute_display_position_falls_back_to_raw_when_outside_threshold():
    match = MapMatchResult(
        lane_id="LANE-01",
        grid_cell_id=None,
        lane_distance_m=45.0,
        map_confidence=0.2,
        snapped_latitude=18.9555,
        snapped_longitude=72.9525,
    )

    lat, lng, snapped = compute_display_position(
        raw_latitude=18.9554,
        raw_longitude=72.9524,
        match=match,
        snap_threshold_m=30.0,
    )

    assert snapped is False
    assert lat == 18.9554
    assert lng == 72.9524


def test_match_map_context_with_history_prefers_previous_lane_when_close():
    result = asyncio.run(
        match_map_context_with_history(
            lat=18.955,
            lng=72.952,
            session=_LaneChoiceSession(),
            previous_lane_id="LANE-PREV",
            heading=90.0,
        )
    )

    assert result.lane_id == "LANE-PREV"
    assert result.lane_distance_m == 12.0
