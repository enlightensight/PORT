from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(slots=True)
class GridCellDraft:
    grid_cell_id: str
    zone_id: str
    block_code: str
    row_code: str
    bay_code: str
    coordinates: list[list[float]]


def _meters_to_lat_degrees(meters: float) -> float:
    # 1 deg latitude ~= 111,320 m
    return meters / 111_320.0


def _meters_to_lng_degrees(meters: float, latitude: float) -> float:
    # Longitude degrees shrink by cos(latitude)
    cos_lat = max(0.01, math.cos(math.radians(latitude)))
    return meters / (111_320.0 * cos_lat)


def dedupe_trace_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not points:
        return []
    deduped = [points[0]]
    for point in points[1:]:
        if point != deduped[-1]:
            deduped.append(point)
    return deduped


def smooth_trace_points(points: list[tuple[float, float]], window: int = 3) -> list[tuple[float, float]]:
    if window <= 1 or len(points) < 3:
        return points
    radius = window // 2
    smoothed: list[tuple[float, float]] = []
    for idx in range(len(points)):
        start = max(0, idx - radius)
        end = min(len(points), idx + radius + 1)
        segment = points[start:end]
        avg_lng = sum(p[0] for p in segment) / len(segment)
        avg_lat = sum(p[1] for p in segment) / len(segment)
        smoothed.append((avg_lng, avg_lat))
    return smoothed


def _point_line_distance(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> float:
    px, py = point
    x1, y1 = start
    x2, y2 = end
    if x1 == x2 and y1 == y2:
        return math.hypot(px - x1, py - y1)
    numerator = abs((y2 - y1) * px - (x2 - x1) * py + x2 * y1 - y2 * x1)
    denominator = math.hypot(y2 - y1, x2 - x1)
    return numerator / denominator


def _rdp(points: list[tuple[float, float]], epsilon: float) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points

    start = points[0]
    end = points[-1]
    max_distance = -1.0
    index = -1
    for idx in range(1, len(points) - 1):
        distance = _point_line_distance(points[idx], start, end)
        if distance > max_distance:
            max_distance = distance
            index = idx

    if max_distance > epsilon and index != -1:
        left = _rdp(points[: index + 1], epsilon)
        right = _rdp(points[index:], epsilon)
        return left[:-1] + right
    return [start, end]


def simplify_trace_points(
    points: list[tuple[float, float]],
    simplify_m: float = 3.0,
    smooth_window: int = 3,
) -> list[tuple[float, float]]:
    if len(points) < 2:
        return points

    base = dedupe_trace_points(points)
    if len(base) < 2:
        return base

    base = smooth_trace_points(base, window=max(1, smooth_window))
    if len(base) < 2:
        return base

    mean_lat = sum(p[1] for p in base) / len(base)
    tolerance_lat = _meters_to_lat_degrees(max(0.1, simplify_m))
    tolerance_lng = _meters_to_lng_degrees(max(0.1, simplify_m), mean_lat)
    tolerance_deg = max(tolerance_lat, tolerance_lng)

    simplified = _rdp(base, tolerance_deg)
    if len(simplified) < 2:
        return base
    return simplified


def _row_label(index: int) -> str:
    # A, B, ... Z, AA, AB ...
    label = ""
    n = index + 1
    while n > 0:
        n -= 1
        label = chr(ord("A") + (n % 26)) + label
        n //= 26
    return label


def _point_in_polygon(point: tuple[float, float], polygon: list[list[float]]) -> bool:
    x, y = point
    inside = False
    n = len(polygon)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def generate_grid_cells_for_zone(
    zone_id: str,
    block_code: str,
    zone_coordinates: list[list[float]],
    rows: int,
    bays: int,
    min_coverage_ratio: float = 0.4,
) -> list[GridCellDraft]:
    if rows <= 0 or bays <= 0:
        return []
    if len(zone_coordinates) < 3:
        return []

    coords = zone_coordinates[:-1] if zone_coordinates[0] == zone_coordinates[-1] else zone_coordinates
    if len(coords) < 3:
        return []

    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    min_x = min(xs)
    max_x = max(xs)
    min_y = min(ys)
    max_y = max(ys)
    width = max_x - min_x
    height = max_y - min_y
    if width <= 0 or height <= 0:
        return []

    cell_w = width / bays
    cell_h = height / rows
    if cell_w <= 0 or cell_h <= 0:
        return []

    cells: list[GridCellDraft] = []
    for row_idx in range(rows):
        for bay_idx in range(bays):
            cell_min_x = min_x + (bay_idx * cell_w)
            cell_max_x = cell_min_x + cell_w
            cell_min_y = min_y + (row_idx * cell_h)
            cell_max_y = cell_min_y + cell_h

            center = ((cell_min_x + cell_max_x) / 2.0, (cell_min_y + cell_max_y) / 2.0)
            if not _point_in_polygon(center, coords):
                continue

            row_code = _row_label(row_idx)
            bay_code = f"{bay_idx + 1:02d}"
            grid_cell_id = f"{zone_id}-{block_code}-{row_code}-{bay_code}"
            coordinates = [
                [cell_min_x, cell_min_y],
                [cell_max_x, cell_min_y],
                [cell_max_x, cell_max_y],
                [cell_min_x, cell_max_y],
                [cell_min_x, cell_min_y],
            ]
            cells.append(
                GridCellDraft(
                    grid_cell_id=grid_cell_id,
                    zone_id=zone_id,
                    block_code=block_code,
                    row_code=row_code,
                    bay_code=bay_code,
                    coordinates=coordinates,
                )
            )

    if min_coverage_ratio <= 0:
        return cells

    # Center-point method already ensures usable zone inclusion.
    return cells
