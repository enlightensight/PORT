from app.services.mapping_tools import generate_grid_cells_for_zone, simplify_trace_points


def test_simplify_trace_points_keeps_line_shape():
    points = [
        (72.9500, 18.9550),
        (72.9501, 18.9550),
        (72.9502, 18.9550),
        (72.9503, 18.9550),
        (72.9504, 18.9550),
        (72.9505, 18.9550),
    ]
    simplified = simplify_trace_points(points, simplify_m=2.0, smooth_window=1)

    assert len(simplified) >= 2
    assert simplified[0] == points[0]
    assert simplified[-1] == points[-1]


def test_generate_grid_cells_for_zone_returns_block_row_bay_cells():
    zone_poly = [
        [72.9500, 18.9550],
        [72.9520, 18.9550],
        [72.9520, 18.9560],
        [72.9500, 18.9560],
        [72.9500, 18.9550],
    ]
    cells = generate_grid_cells_for_zone(
        zone_id="YARD-A1",
        block_code="B1",
        zone_coordinates=zone_poly,
        rows=2,
        bays=3,
    )

    assert len(cells) == 6
    assert cells[0].zone_id == "YARD-A1"
    assert cells[0].block_code == "B1"
    assert cells[0].row_code in {"A", "B"}
    assert cells[0].bay_code in {"01", "02", "03"}
    assert cells[0].grid_cell_id.startswith("YARD-A1-B1-")
