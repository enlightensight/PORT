"""
JNPT Port geometry: Lane-based routing graph.

Builds a connected graph from terminal lanes (loaded from DB via API).
Supports Dijkstra shortest-path routing between zones using actual road geometry.
"""

from __future__ import annotations

import heapq
import logging
import math
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("simulator")

# ── Zone polygons (JNPT Terminal - Aligned with Satellite Imagery) ─────────
# Coordinates extracted from Google Maps satellite view
# Format: [(lng, lat), ...] in WGS84 standard

ZONE_POLYGONS: Dict[str, List[Tuple[float, float]]] = {
    # Berths along waterfront (left side of terminal)
    "BERTH-B1": [
        (72.9480, 18.9538),  # Southwest
        (72.9500, 18.9538),  # Southeast  
        (72.9500, 18.9548),  # Northeast
        (72.9480, 18.9548),  # Northwest
        (72.9480, 18.9538),  # Close polygon
    ],
    "BERTH-B2": [
        (72.9480, 18.9548),
        (72.9500, 18.9548),
        (72.9500, 18.9558),
        (72.9480, 18.9558),
        (72.9480, 18.9548),
    ],
    
    # Container yard blocks (center/right area)
    "STACK-A1-1": [
        (72.9505, 18.9520),
        (72.9535, 18.9520),
        (72.9535, 18.9540),
        (72.9505, 18.9540),
        (72.9505, 18.9520),
    ],
    "STACK-A1-2": [
        (72.9535, 18.9520),
        (72.9565, 18.9520),
        (72.9565, 18.9540),
        (72.9535, 18.9540),
        (72.9535, 18.9520),
    ],
    "STACK-A1-3": [
        (72.9505, 18.9500),
        (72.9550, 18.9500),
        (72.9550, 18.9520),
        (72.9505, 18.9520),
        (72.9505, 18.9500),
    ],
    
    # Gate area (bottom-right of terminal)
    "GATE-MAIN": [
        (72.9570, 18.9490),
        (72.9590, 18.9490),
        (72.9590, 18.9510),
        (72.9570, 18.9510),
        (72.9570, 18.9490),
    ],
    
    # Parking area
    "PARKING": [
        (72.9560, 18.9495),
        (72.9575, 18.9495),
        (72.9575, 18.9510),
        (72.9560, 18.9510),
        (72.9560, 18.9495),
    ],
    
    # RTG yard area
    "RTG-YARD": [
        (72.9505, 18.9530),
        (72.9565, 18.9530),
        (72.9565, 18.9555),
        (72.9505, 18.9555),
        (72.9505, 18.9530),
    ],
}

ZONE_CENTERS: Dict[str, Tuple[float, float]] = {
    z: (sum(p[0] for p in pts[:-1]) / (len(pts) - 1), sum(p[1] for p in pts[:-1]) / (len(pts) - 1))
    for z, pts in ZONE_POLYGONS.items()
}

# ── Lane-based routing graph ──────────────────────────────────────────────
# Nodes are unique coordinates (lng, lat) from lane geometries.
# Edges connect consecutive points within each lane (bidirectional by default).
# If two lanes share a coordinate (within tolerance), they are automatically connected.
# INTERSECTIONS: Nodes with 3+ connections are treated as intersections where trucks can change lanes.

WAYPOINTS: Dict[str, Tuple[float, float]] = {}  # node_id -> (lng, lat)
EDGES: List[Tuple[str, str]] = []  # (node_a, node_b)
_GRAPH: Dict[str, List[Tuple[str, float]]] = {}  # adjacency list: node -> [(neighbor, distance_m)]
_INTERSECTIONS: set[str] = set()  # Nodes where 3+ lanes meet (trucks can change lanes here)

# Tolerance for merging lane endpoints (10 meters - increased for better intersection detection)
_NODE_MERGE_TOLERANCE_M = 10.0
# Intersection detection threshold (nodes with this many connections are intersections)
_INTERSECTION_THRESHOLD = 3
# U-turn allowance distance (meters) - allow U-turns if within this distance of target
_U_TURN_ALLOWANCE_M = 50.0

_M_PER_DEG_LAT = 110600.0
_M_PER_DEG_LNG = 105300.0

# Mapping from raw coordinates to canonical node IDs (for endpoint merging)
_coord_to_node: Dict[Tuple[float, float], str] = {}
_node_counter = 0


def _get_or_create_node(lng: float, lat: float, is_endpoint: bool = False) -> str:
    """Get existing node ID for coordinates, or create a new one.

    For lane endpoints (is_endpoint=True), merges coordinates within tolerance
    to allow lane-to-lane connections at intersections.
    For intermediate points along a lane, only exact matches are merged,
    preventing false connections between parallel lanes.
    """
    global _node_counter

    # Check for exact match first
    coord = (round(lng, 7), round(lat, 7))
    if coord in _coord_to_node:
        return _coord_to_node[coord]

    # For endpoints only, check for nearby match within tolerance
    # This allows lanes that share an intersection point to connect
    if is_endpoint:
        for existing_coord, existing_node in list(_coord_to_node.items()):
            dlng = (coord[0] - existing_coord[0]) * _M_PER_DEG_LNG
            dlat = (coord[1] - existing_coord[1]) * _M_PER_DEG_LAT
            dist = math.sqrt(dlng ** 2 + dlat ** 2)
            if dist < _NODE_MERGE_TOLERANCE_M:
                return existing_node

    # Create new node
    _node_counter += 1
    node_id = f"N-{_node_counter:04d}"
    WAYPOINTS[node_id] = coord
    _coord_to_node[coord] = node_id
    return node_id


def _haversine_m(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """Haversine distance in metres between two (lng, lat) points."""
    lng1, lat1 = math.radians(p1[0]), math.radians(p1[1])
    lng2, lat2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def _intersection_walk_fallback(
    from_zone: str,
    to_zone: str,
    start_node: str,
    end_node: str,
) -> List[Tuple[float, float]]:
    """Route from start_node to nearest intersection, then try to reach end_node.

    Instead of cutting diagonally across containers, the truck follows its
    current lane to the nearest intersection, then attempts full routing.
    """
    # BFS from start_node to find nearest intersection
    visited = {start_node}
    queue = [(start_node, [])]

    while queue:
        current, path = queue.pop(0)
        if current in _INTERSECTIONS and current != start_node:
            # Found intersection, now try routing from here to end
            path_with_intersection = [WAYPOINTS[n] for n in path] + [WAYPOINTS[current]]

            # Try to find path from this intersection to the target
            int_path = _dijkstra_path(current, end_node)
            if int_path:
                full_route = path_with_intersection + int_path[1:]
                logger.info(
                    f"Intersection walk fallback: {from_zone} -> {to_zone}, "
                    f"{len(full_route)} waypoints via intersection {current}"
                )
                return full_route
            break

        for neighbor, _weight in _GRAPH.get(current, []):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, path + [current]))

    # If no intersection path works, just return waypoints along current lane
    # from start node to all reachable nodes, heading toward target
    from_center = ZONE_CENTERS.get(from_zone, (72.9550, 18.9510))
    to_center = ZONE_CENTERS.get(to_zone, (72.9500, 18.9545))

    # Walk the graph from start_node following edges that head toward target
    route = [WAYPOINTS[start_node]]
    visited = {start_node}
    current = start_node
    max_steps = 50

    for _ in range(max_steps):
        neighbors = _GRAPH.get(current, [])
        if not neighbors:
            break

        # Pick neighbor that heads most toward target zone center
        best_neighbor = None
        best_score = float("inf")
        for neighbor, weight in neighbors:
            if neighbor in visited:
                continue
            n_coord = WAYPOINTS[neighbor]
            # Score: distance toward target + edge weight
            d_to_target = _haversine_m(n_coord, to_center)
            score = d_to_target + weight
            if score < best_score:
                best_score = score
                best_neighbor = neighbor

        if best_neighbor is None:
            break

        visited.add(best_neighbor)
        route.append(WAYPOINTS[best_neighbor])
        current = best_neighbor

        # Check if we've reached the target area
        if _haversine_m(WAYPOINTS[current], to_center) < 50:
            break

    logger.info(f"Greedy lane-following route {from_zone} -> {to_zone}: {len(route)} waypoints")
    return route


def _build_graph() -> None:
    """Build the adjacency-list graph from WAYPOINTS and EDGES.

    Also detects intersections (nodes with 3+ connections) where trucks can change lanes.
    """
    global _GRAPH, _INTERSECTIONS
    _GRAPH = {n: [] for n in WAYPOINTS}
    
    # Build adjacency list
    for a, b in EDGES:
        if a in WAYPOINTS and b in WAYPOINTS:
            d = _haversine_m(WAYPOINTS[a], WAYPOINTS[b])
            _GRAPH[a].append((b, d))
            _GRAPH[b].append((a, d))  # Bidirectional roads - allows U-turns
    
    # Detect intersections: nodes with 3+ connections are intersections
    _INTERSECTIONS = set()
    for node_id, neighbors in _GRAPH.items():
        if len(neighbors) >= _INTERSECTION_THRESHOLD:
            _INTERSECTIONS.add(node_id)
    
    logger.info(
        f"Built routing graph: {len(WAYPOINTS)} nodes, {len(EDGES)} edges, "
        f"{len(_INTERSECTIONS)} intersections"
    )


def reload_network_from_db(lanes_data: List[dict]) -> None:
    """Rebuild the routing graph from terminal lane data.
    
    Each lane is a LineString with coordinates [[lng, lat], ...].
    Consecutive points in a lane become edges.
    Shared endpoints are automatically merged.
    """
    global WAYPOINTS, EDGES, _coord_to_node, _node_counter
    
    # Reset
    WAYPOINTS = {}
    EDGES = []
    _coord_to_node = {}
    _node_counter = 0
    
    for lane in lanes_data:
        coords = lane.get("coordinates", [])
        if len(coords) < 2:
            continue

        lane_id = lane.get("lane_id", "unknown")
        logger.debug(f"Processing lane {lane_id} with {len(coords)} points")

        # Create nodes for each coordinate in the lane
        # First and last points are endpoints (mergeable with other lane endpoints)
        lane_nodes = []
        for i, coord in enumerate(coords):
            lng, lat = float(coord[0]), float(coord[1])
            is_endpoint = (i == 0) or (i == len(coords) - 1)
            node_id = _get_or_create_node(lng, lat, is_endpoint=is_endpoint)
            lane_nodes.append(node_id)
        
        # Create edges between consecutive points
        for i in range(len(lane_nodes) - 1):
            edge = (lane_nodes[i], lane_nodes[i + 1])
            if edge not in EDGES and (edge[1], edge[0]) not in EDGES:
                EDGES.append(edge)
    
    _build_graph()
    logger.info(
        f"Built routing graph: {len(WAYPOINTS)} nodes, {len(EDGES)} edges from {len(lanes_data)} lanes"
    )


def get_route(from_zone: str, to_zone: str) -> Optional[List[Tuple[float, float]]]:
    """Find shortest path between two zones using Dijkstra on the lane graph.

    Supports lane changes at intersections and U-turns when needed.
    Returns a list of (lng, lat) waypoints along the route, or None if no path exists.
    """
    if not WAYPOINTS or not _GRAPH:
        logger.warning("Routing graph not initialized, cannot compute route")
        return None

    def find_nearest_node(zone_name: str) -> Optional[str]:
        """Find the nearest graph node to a zone's center."""
        center = ZONE_CENTERS.get(zone_name)
        if not center:
            # Try to find by partial match or similar name
            for zname, zcenter in ZONE_CENTERS.items():
                if zone_name.upper() in zname.upper() or zname.upper() in zone_name.upper():
                    center = zcenter
                    break

        if not center:
            logger.warning(f"Zone '{zone_name}' not found in ZONE_CENTERS")
            return None

        best_node, best_dist = None, float("inf")
        for node_id, coord in WAYPOINTS.items():
            # Quick Euclidean distance in degrees (good enough for nearest)
            d = (center[0] - coord[0]) ** 2 + (center[1] - coord[1]) ** 2
            if d < best_dist:
                best_dist = d
                best_node = node_id

        return best_node

    def find_nearest_intersection(node_id: str) -> Optional[str]:
        """Find the nearest intersection node to a given node.
        
        Trucks can change lanes at intersections.
        """
        if node_id in _INTERSECTIONS:
            return node_id
        
        best_intersection = None
        best_dist = float("inf")
        
        for int_id in _INTERSECTIONS:
            # BFS to find distance to intersection
            visited = {node_id}
            queue = [(node_id, 0.0)]
            
            while queue:
                current, dist = queue.pop(0)
                if current == int_id:
                    if dist < best_dist:
                        best_dist = dist
                        best_intersection = int_id
                    break
                
                for neighbor, weight in _GRAPH.get(current, []):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, dist + weight))
        
        return best_intersection

    start_node = find_nearest_node(from_zone)
    end_node = find_nearest_node(to_zone)

    if not start_node or not end_node:
        logger.warning(f"Cannot find nodes for route: {from_zone} -> {to_zone}")
        return None

    if start_node == end_node:
        logger.debug(f"Start and end node are the same for {from_zone} -> {to_zone}")
        return [WAYPOINTS[start_node]]

    # Dijkstra's algorithm with intersection-aware routing
    # This allows trucks to change lanes at intersections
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

        if d > dist.get(u, float("inf")):
            continue

        for v, w in _GRAPH.get(u, []):
            if v not in visited and d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                prev[v] = u
                heapq.heappush(heap, (d + w, v))

    # Reconstruct path
    if end_node not in prev:
        logger.warning(f"No direct path found: {from_zone} -> {to_zone}")
        logger.info(f"Graph stats: {len(WAYPOINTS)} nodes, {len(EDGES)} edges, {len(_INTERSECTIONS)} intersections")

        # Try to find path via nearest intersection
        start_int = find_nearest_intersection(start_node)
        end_int = find_nearest_intersection(end_node)

        if start_int and end_int and start_int != end_node and end_int != start_node:
            logger.info(f"Trying route via intersections: {start_node} -> {start_int} -> {end_int} -> {end_node}")

            # Find path: start -> start_int -> end_int -> end
            path1 = _dijkstra_path(start_node, start_int)
            path2 = _dijkstra_path(start_int, end_int)
            path3 = _dijkstra_path(end_int, end_node)

            if path1 and path2 and path3:
                # Combine paths, removing duplicates at junctions
                combined = path1[:-1] + path2[:-1] + path3
                logger.info(f"Route via intersections: {len(combined)} waypoints")
                return combined

        # Fallback: walk along current lane to nearest intersection, then try routing
        logger.info(f"Using intersection-walk fallback: {from_zone} -> {to_zone}")
        return _intersection_walk_fallback(from_zone, to_zone, start_node, end_node)

    path = []
    node = end_node
    while node is not None:
        path.append(WAYPOINTS[node])
        node = prev.get(node)

    path.reverse()
    logger.info(f"Route {from_zone} -> {to_zone}: {len(path)} waypoints, {dist.get(end_node, 0):.0f}m")
    return path


def _dijkstra_path(start_node: str, end_node: str) -> Optional[List[Tuple[float, float]]]:
    """Simple Dijkstra path between two nodes."""
    if start_node == end_node:
        return [WAYPOINTS[start_node]]
    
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

        if d > dist.get(u, float("inf")):
            continue

        for v, w in _GRAPH.get(u, []):
            if v not in visited and d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                prev[v] = u
                heapq.heappush(heap, (d + w, v))

    if end_node not in prev:
        return None

    path = []
    node = end_node
    while node is not None:
        path.append(WAYPOINTS[node])
        node = prev.get(node)

    path.reverse()
    return path


def get_zone_center(zone_name: str) -> Tuple[float, float]:
    """Get the center coordinates of a zone."""
    if zone_name in ZONE_CENTERS:
        return ZONE_CENTERS[zone_name]
    
    # Fallback: try partial match
    for zname, center in ZONE_CENTERS.items():
        if zone_name.upper() in zname.upper() or zname.upper() in zone_name.upper():
            return center
    
    # Default fallback (northwest corner of terminal)
    logger.warning(f"Zone '{zone_name}' not found, using default center")
    return (72.9470, 18.9545)


def reload_zones_from_db(zones_data: List[dict]) -> None:
    """Update ZONE_CENTERS and ZONE_POLYGONS from database zone data.

    Only updates if DB has zones; otherwise keeps default built-in centers.
    """
    global ZONE_CENTERS, ZONE_POLYGONS

    if not zones_data:
        logger.warning("No zones in database, keeping default built-in zones")
        return

    new_centers = {}
    new_polys = {}

    for z in zones_data:
        zid = z.get("zone_id", "")
        coords = z.get("coordinates", [])
        if not coords:
            continue

        new_polys[zid] = coords

        # Calculate center from polygon coordinates
        if coords:
            clng = sum(p[0] for p in coords) / len(coords)
            clat = sum(p[1] for p in coords) / len(coords)
            new_centers[zid] = (clng, clat)

    if new_centers:
        # Merge with defaults (don't lose built-in zones)
        ZONE_CENTERS.update(new_centers)
        ZONE_POLYGONS.update(new_polys)
        logger.info(f"Reloaded {len(zones_data)} zones from database (total: {len(ZONE_CENTERS)})")


def get_all_graph_nodes() -> List[Tuple[str, Tuple[float, float]]]:
    """Return all graph nodes for debugging/visualization."""
    return list(WAYPOINTS.items())


def get_graph_stats() -> dict:
    """Return statistics about the routing graph."""
    return {
        "nodes": len(WAYPOINTS),
        "edges": len(EDGES),
        "zones": len(ZONE_CENTERS),
    }


def build_default_road_network() -> None:
    """Build a realistic default road network connecting all zones.
    
    This is used when the database doesn't have enough lane data.
    Creates roads between berths, yards, gate, and parking areas.
    
    Coordinates aligned with real JNPT terminal layout:
    - Berths along waterfront (left side)
    - Container yards in blocks (center/right)
    - Gate entrance at bottom-right
    - Roads following actual terminal layout
    """
    global WAYPOINTS, EDGES, _coord_to_node, _node_counter
    
    # Reset
    WAYPOINTS = {}
    EDGES = []
    _coord_to_node = {}
    _node_counter = 0
    
    # Define realistic road network based on JNPT terminal layout
    # Coordinates in WGS84 format (longitude, latitude)
    # Road network follows actual terminal geometry
    roads = {
        # ── MAIN ENTRANCE ROAD: Gate → Terminal Interior ──
        "GATE-ENTRY": [
            (72.9590, 18.9490),  # Main gate entrance (bottom-right)
            (72.9580, 18.9500),  # Gate checkpoint
            (72.9570, 18.9510),  # Gate plaza
        ],
        
        # ── EAST-WEST ARTERIAL ROAD: Main truck route through terminal ──
        "MAIN-ARROW-WEST": [
            (72.9570, 18.9510),  # From gate
            (72.9560, 18.9515),  # 
            (72.9550, 18.9520),  # Mid terminal
            (72.9540, 18.9525),  # 
            (72.9530, 18.9530),  # Yard area
            (72.9520, 18.9535),  # Approaching berths
            (72.9510, 18.9540),  # 
            (72.9500, 18.9545),  # Berth approach
        ],
        
        # ── NORTH-SOUTH ROAD: Parallel to berths ──
        "BERTH-ROAD": [
            (72.9500, 18.9545),  # Southern berth area
            (72.9500, 18.9550),  # 
            (72.9500, 18.9555),  # Mid berth
            (72.9500, 18.9560),  # 
            (72.9500, 18.9565),  # Northern berth area
        ],
        
        # ── YARD ACCESS ROADS: Between container blocks ──
        "YARD-ROW-1": [
            (72.9530, 18.9530),  # From main road
            (72.9535, 18.9535),  # Between yard blocks
            (72.9540, 18.9540),  # 
            (72.9545, 18.9545),  # Deep in yard
        ],
        
        "YARD-ROW-2": [
            (72.9540, 18.9525),  # From main road
            (72.9545, 18.9530),  # 
            (72.9550, 18.9535),  # Between stacks
            (72.9555, 18.9540),  # 
        ],
        
        "YARD-ROW-3": [
            (72.9550, 18.9520),  # From main road
            (72.9555, 18.9525),  # 
            (72.9560, 18.9530),  # Outer yard area
            (72.9565, 18.9535),  # 
        ],
        
        # ── RETURN ROAD: Berths → Gate (different path) ──
        "RETURN-ROAD": [
            (72.9500, 18.9565),  # Northern berth area
            (72.9510, 18.9560),  # 
            (72.9520, 18.9555),  # 
            (72.9530, 18.9550),  # 
            (72.9540, 18.9545),  # 
            (72.9550, 18.9540),  # 
            (72.9560, 18.9535),  # 
            (72.9570, 18.9530),  # 
            (72.9580, 18.9520),  # Approaching gate
            (72.9590, 18.9510),  # Gate area
            (72.9590, 18.9490),  # Exit gate
        ],
        
        # ── BERTH ACCESS ROADS: To individual berth positions ──
        "BERTH-B1-ACCESS": [
            (72.9500, 18.9545),  # From berth road
            (72.9495, 18.9545),  # 
            (72.9490, 18.9545),  # Berth B1 position
            (72.9485, 18.9545),  # End of berth B1
        ],
        
        "BERTH-B2-ACCESS": [
            (72.9500, 18.9555),  # From berth road
            (72.9495, 18.9555),  # 
            (72.9490, 18.9555),  # Berth B2 position
            (72.9485, 18.9555),  # End of berth B2
        ],
        
        # ── YARD BLOCK CONNECTIONS ──
        "YARD-A1-ACCESS": [
            (72.9530, 18.9530),  # From main road
            (72.9525, 18.9535),  # Into yard block A1
            (72.9520, 18.9540),  # Deep in A1
        ],
        
        "YARD-A2-ACCESS": [
            (72.9540, 18.9540),  # From yard road
            (72.9535, 18.9545),  # Into yard block A2
            (72.9530, 18.9550),  # Deep in A2
        ],
        
        "YARD-A3-ACCESS": [
            (72.9550, 18.9535),  # From yard road
            (72.9545, 18.9540),  # Into yard block A3
            (72.9540, 18.9545),  # Deep in A3
        ],
    }
    
    # Build graph from roads
    for road_name, waypoints in roads.items():
        logger.debug(f"Adding road {road_name} with {len(waypoints)} waypoints")
        
        road_nodes = []
        for lng, lat in waypoints:
            node_id = _get_or_create_node(lng, lat)
            road_nodes.append(node_id)
        
        # Create edges between consecutive points
        for i in range(len(road_nodes) - 1):
            edge = (road_nodes[i], road_nodes[i + 1])
            if edge not in EDGES and (edge[1], edge[0]) not in EDGES:
                EDGES.append(edge)
    
    _build_graph()
    logger.info(
        f"Built default road network: {len(WAYPOINTS)} nodes, {len(EDGES)} edges from {len(roads)} roads"
    )
