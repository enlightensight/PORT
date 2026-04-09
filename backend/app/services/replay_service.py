import logging
import math
import heapq
from datetime import datetime, timedelta

from sqlalchemy import text

from app.core.database import async_session

logger = logging.getLogger(__name__)

_lane_graph = {}
_M_LAT = 110600.0
_M_LNG = 105300.0
_NODE_TOLERANCE = 10.0


def _haversine(p1, p2):
    lng1, lat1 = math.radians(p1[0]), math.radians(p1[1])
    lng2, lat2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def _point_to_segment_dist(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return _haversine(p, a)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    proj = (ax + t * dx, ay + t * dy)
    return _haversine(p, proj)


async def _load_lane_graph():
    """Build adjacency graph from terminal lanes - tracks lane segments for full geometry tracing."""
    global _lane_graph
    if _lane_graph.get("loaded"):
        return _lane_graph

    async with async_session() as session:
        result = await session.execute(
            text("SELECT lane_id, ST_AsGeoJSON(geometry)::json FROM terminal_lanes ORDER BY lane_id")
        )
        lanes = result.fetchall()

    if not lanes:
        _lane_graph = {"loaded": True, "nodes": {}, "edges": [], "adj": {}, "intersections": set(),
                       "lane_coords": [], "edge_lane_segments": {}}
        return _lane_graph

    coord_to_node = {}
    nodes = {}
    edges = []
    nid = [0]
    lane_coords = []
    # Track which lane each edge belongs to, and the segment coordinates
    edge_lane_segments = {}  # (node_a, node_b) -> list of [lng, lat] coords

    def get_node(lng, lat, is_ep=False):
        c = (round(lng, 7), round(lat, 7))
        if c in coord_to_node:
            return coord_to_node[c]
        if is_ep:
            for ec, en in list(coord_to_node.items()):
                dlng = (c[0] - ec[0]) * _M_LNG
                dlat = (c[1] - ec[1]) * _M_LAT
                if math.sqrt(dlng ** 2 + dlat ** 2) < _NODE_TOLERANCE:
                    return en
        nid[0] += 1
        n = f"N-{nid[0]:04d}"
        nodes[n] = c
        coord_to_node[c] = n
        return n

    for lane_id, geojson in lanes:
        coords = geojson.get("coordinates", [])
        if len(coords) < 2:
            continue
        lane_coords.append(coords)
        lane_nodes = []
        for i, co in enumerate(coords):
            is_ep = (i == 0) or (i == len(coords) - 1)
            lane_nodes.append(get_node(float(co[0]), float(co[1]), is_ep))
        for i in range(len(lane_nodes) - 1):
            a, b = lane_nodes[i], lane_nodes[i + 1]
            if (a, b) not in edges and (b, a) not in edges:
                edges.append((a, b))
                # Store the full lane segment coordinates for this edge
                # Include all intermediate points from the original lane
                segment_coords = [
                    [float(coords[i][0]), float(coords[i][1])],
                    [float(coords[i + 1][0]), float(coords[i + 1][1])]
                ]
                edge_lane_segments[(a, b)] = segment_coords
                edge_lane_segments[(b, a)] = list(reversed(segment_coords))

    adj = {n: [] for n in nodes}
    for a, b in edges:
        if a in nodes and b in nodes:
            d = _haversine(nodes[a], nodes[b])
            adj[a].append((b, d))
            adj[b].append((a, d))

    intersections = {n for n, nb in adj.items() if len(nb) >= 3}

    _lane_graph = {
        "loaded": True,
        "nodes": nodes,
        "edges": edges,
        "adj": adj,
        "intersections": intersections,
        "lane_coords": lane_coords,
        "edge_lane_segments": edge_lane_segments,
    }
    logger.info(f"Loaded lane graph: {len(nodes)} nodes, {len(edges)} edges, {len(intersections)} intersections")
    return _lane_graph


def _dijkstra_path(graph, start_node, end_node):
    """Dijkstra shortest path on lane graph, returning full lane geometry."""
    if start_node == end_node:
        return [graph["nodes"][start_node]]
    dist = {start_node: 0.0}
    prev = {start_node: None}
    heap = [(0.0, start_node)]
    visited = set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in visited:
            continue
        visited.add(u)
        if u == end_node:
            break
        for v, w in graph["adj"].get(u, []):
            if v not in visited and d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                prev[v] = u
                heapq.heappush(heap, (d + w, v))
    if end_node not in prev:
        return None

    # Reconstruct path as sequence of nodes
    node_path = []
    node = end_node
    while node is not None:
        node_path.append(node)
        node = prev.get(node)
    node_path.reverse()

    # Expand node path into full lane coordinates
    full_path = []
    for i in range(len(node_path) - 1):
        a, b = node_path[i], node_path[i + 1]
        segment = graph["edge_lane_segments"].get((a, b))
        if segment:
            if not full_path:
                full_path.extend(segment)
            else:
                # Skip first point to avoid duplication (it's the same as last point of previous segment)
                full_path.extend(segment[1:])
        else:
            # Fallback: use node coordinates directly
            coord = graph["nodes"].get(b)
            if coord:
                full_path.append(list(coord))

    return full_path


def _snap_to_lane(lng, lat):
    """Snap GPS point to nearest lane segment with interpolated position."""
    if not _lane_graph.get("lane_coords"):
        return lng, lat

    best_dist = float("inf")
    best_point = (lng, lat)

    for lane_pts in _lane_graph["lane_coords"]:
        for i in range(len(lane_pts) - 1):
            a = (lane_pts[i][0], lane_pts[i][1])
            b = (lane_pts[i + 1][0], lane_pts[i + 1][1])
            d = _point_to_segment_dist((lng, lat), a, b)
            if d < best_dist:
                best_dist = d
                t = max(0, min(1, ((lng - a[0]) * (b[0] - a[0]) + (lat - a[1]) * (b[1] - a[1])) / ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + 1e-10)))
                best_point = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))

    return best_point[0], best_point[1]


def _snap_to_node(lng, lat):
    """Snap to nearest graph node."""
    if not _lane_graph["nodes"]:
        return None
    best, best_d = None, float("inf")
    for nid, coord in _lane_graph["nodes"].items():
        d = _haversine(coord, (lng, lat))
        if d < best_d:
            best_d = d
            best = nid
    return best


async def get_replay_data(vehicle_id: str, start: datetime, end: datetime) -> dict:
    """Historical replay that follows the SAME lane routes as the simulator.

    1. Load lane graph (identical to simulator's graph building)
    2. Snap each raw GPS point to lane network
    3. Connect consecutive snapped points via Dijkstra on lane graph
    4. Interpolate waypoints along the lane-constrained path
    """
    graph = await _load_lane_graph()

    async with async_session() as session:
        result = await session.execute(
            text("""
                SELECT t.time::text, t.latitude, t.longitude, t.heading, t.speed, t.zone_id
                FROM telemetry t
                WHERE t.vehicle_id = :vid AND t.time >= :start AND t.time <= :end
                ORDER BY t.time ASC
            """),
            {"vid": vehicle_id, "start": start, "end": end}
        )
        raw_points = []
        for r in result.fetchall():
            lat = float(r[1]) if r[1] else None
            lng = float(r[2]) if r[2] else None
            if lat and lng and 18.90 <= lat <= 19.00 and 72.90 <= lng <= 73.00:
                # Snap to lane network
                snap_lng, snap_lat = _snap_to_lane(lng, lat)
                raw_points.append({
                    "time": r[0], "latitude": snap_lat, "longitude": snap_lng,
                    "raw_lat": lat, "raw_lng": lng,
                    "heading": float(r[3]) if r[3] else 0,
                    "speed": float(r[4]) if r[4] else 0,
                    "zone_id": r[5],
                })

        # Jobs
        result = await session.execute(
            text("""
                SELECT job_id, vehicle_id, container_id, pickup_zone, drop_zone,
                       status, assigned_at::text, priority
                FROM jobs
                WHERE vehicle_id = :vid AND assigned_at >= :start_buffer AND assigned_at <= :end
                ORDER BY assigned_at ASC
            """),
            {"vid": vehicle_id, "start_buffer": start - timedelta(hours=8), "end": end}
        )
        jobs = [{"job_id": r[0], "vehicle_id": r[1], "container_id": r[2] or "",
                  "pickup_zone": r[3], "drop_zone": r[4], "status": r[5],
                  "assigned_at": r[6], "priority": r[7]} for r in result.fetchall()]

        # Zones
        result = await session.execute(
            text("SELECT zone_id, zone_name, zone_type, color, ST_AsGeoJSON(geometry)::json FROM zones")
        )
        zone_data = []
        for r in result.fetchall():
            geo = r[4]
            coords = geo["coordinates"][0] if geo else []
            zone_data.append({"zone_id": r[0], "zone_name": r[1], "zone_type": r[2], "color": r[3], "coordinates": coords})

        # Lanes
        result = await session.execute(
            text("SELECT lane_id, lane_name, ST_AsGeoJSON(geometry)::json FROM terminal_lanes")
        )
        lane_data = [{"lane_id": r[0], "lane_name": r[1], "geometry": r[2]} for r in result.fetchall()]

    # Build lane-following route (same as simulator)
    output_points = []
    if raw_points and graph["nodes"]:
        # Snap each point to nearest node
        snapped = []
        for pt in raw_points:
            node = _snap_to_node(pt["longitude"], pt["latitude"])
            if node:
                snapped.append((pt, node))

        if snapped:
            output_points.append({
                "time": snapped[0][0]["time"], "latitude": snapped[0][0]["latitude"],
                "longitude": snapped[0][0]["longitude"], "heading": snapped[0][0]["heading"],
                "speed": snapped[0][0]["speed"], "zone_id": snapped[0][0]["zone_id"], "snapped": True,
            })

            for i in range(1, len(snapped)):
                prev_pt, prev_node = snapped[i - 1]
                curr_pt, curr_node = snapped[i]

                if prev_node == curr_node:
                    continue

                seg = _dijkstra_path(graph, prev_node, curr_node)
                if seg and len(seg) > 1:
                    total_d = sum(_haversine(seg[j], seg[j + 1]) for j in range(len(seg) - 1))
                    if total_d > 0:
                        t0 = datetime.fromisoformat(prev_pt["time"])
                        t1 = datetime.fromisoformat(curr_pt["time"])
                        dt = (t1 - t0).total_seconds()
                        for j in range(1, len(seg)):
                            d = sum(_haversine(seg[k], seg[k + 1]) for k in range(j))
                            frac = d / total_d
                            t = (t0 + timedelta(seconds=frac * dt)).isoformat()
                            output_points.append({
                                "time": t, "latitude": round(seg[j][1], 7),
                                "longitude": round(seg[j][0], 7),
                                "speed": round(prev_pt["speed"] + frac * (curr_pt["speed"] - prev_pt["speed"]), 1),
                                "heading": prev_pt["heading"], "zone_id": curr_pt["zone_id"], "snapped": True,
                            })
                else:
                    output_points.append({
                        "time": curr_pt["time"], "latitude": curr_pt["latitude"],
                        "longitude": curr_pt["longitude"], "speed": curr_pt["speed"],
                        "heading": curr_pt["heading"], "zone_id": curr_pt["zone_id"], "snapped": True,
                    })

    if not output_points and raw_points:
        output_points = [{"time": pt["time"], "latitude": pt["latitude"], "longitude": pt["longitude"],
                          "heading": pt["heading"], "speed": pt["speed"], "zone_id": pt["zone_id"], "snapped": True}
                         for pt in raw_points]

    logger.info(f"Replay {vehicle_id}: {len(output_points)} lane-following points from {len(raw_points)} raw")

    return {
        "vehicle_id": vehicle_id, "points": output_points, "jobs": jobs,
        "segments": [], "planned_route": [], "deviation": None,
        "zones": zone_data, "lanes": lane_data,
    }
