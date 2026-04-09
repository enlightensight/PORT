"""
Single-vehicle simulator.

Produces realistic GPS telemetry for one ITV or RTG as it follows waypoint
routes between port zones.
"""

from __future__ import annotations

import math
import random
import time
from typing import Dict, List, Optional, Tuple


# Metres-per-degree at JNPT latitude (~18.95 N)
# Source: WGS84 ellipsoid approximations
_M_PER_DEG_LAT = 110600.0 
_M_PER_DEG_LNG = 105300.0

# GPS noise magnitude expressed in degrees
_NOISE_DEG = 0.00001


def _bearing(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """Compass bearing in degrees from p1 to p2 (both lng, lat)."""
    dlng = math.radians(p2[0] - p1[0])
    lat1 = math.radians(p1[1])
    lat2 = math.radians(p2[1])
    x = math.sin(dlng) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlng)
    brng = math.degrees(math.atan2(x, y))
    return brng % 360.0


def _distance_m(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """Euclidean distance in metres between two (lng, lat) points."""
    dlat = (p2[1] - p1[1]) * _M_PER_DEG_LAT
    dlng = (p2[0] - p1[0]) * _M_PER_DEG_LNG
    return math.sqrt(dlat * dlat + dlng * dlng)


class VehicleSim:
    """Simulates a single port vehicle (ITV or RTG)."""

    def __init__(
        self,
        vehicle_id: str,
        vehicle_type: str,
        start_lng: float,
        start_lat: float,
    ) -> None:
        self.vehicle_id = vehicle_id
        self.vehicle_type = vehicle_type

        # Current state
        self.lng = start_lng
        self.lat = start_lat
        self.heading = 0.0
        self.speed_kmh = 0.0

        if vehicle_type == "rtg":
            self.min_speed = 0.5
            self.max_speed = 2.0
        else:
            self.min_speed = 5.0
            self.max_speed = 25.0

        self._route: List[Tuple[float, float]] = []
        self._route_idx: int = 0
        self._target_speed: float = 0.0
        self._hdop_base = random.uniform(0.8, 1.2)

    def assign_route(self, waypoints: List[Tuple[float, float]]) -> None:
        """Start following a list of (lng, lat) waypoints."""
        if not waypoints:
            return
        # Log the number of waypoints to verify it's a road-path not a straight line
        import logging
        logger = logging.getLogger("simulator")
        logger.info(f"Vehicle {self.vehicle_id} assigned route with {len(waypoints)} waypoints "
                   f"(progress: 0/{len(waypoints)})")
        self._route = list(waypoints)
        self._route_idx = 0
        self._target_speed = random.uniform(self.min_speed, self.max_speed)

    def is_idle(self) -> bool:
        return len(self._route) == 0 or self._route_idx >= len(self._route)

    def is_at_destination(self) -> bool:
        return self._route_idx >= len(self._route) and len(self._route) > 0

    def force_idle(self) -> None:
        self._route = []
        self._route_idx = 0
        self.speed_kmh = 0.0

    def get_current_position(self) -> Tuple[float, float]:
        """Return current (lng, lat) position."""
        return (self.lng, self.lat)

    def get_remaining_waypoints(self) -> int:
        """Return number of remaining waypoints in current route."""
        if self.is_idle():
            return 0
        return len(self._route) - self._route_idx

    def get_route_progress(self) -> float:
        """Return route progress as a percentage (0-100)."""
        if not self._route or len(self._route) <= 1:
            return 100.0
        return (self._route_idx / (len(self._route) - 1)) * 100.0

    def update(self, dt: float) -> Dict:
        if not self.is_idle():
            self._move(dt)
            import logging
            if self._route_idx < len(self._route):
                logging.getLogger("simulator").debug(
                    f"{self.vehicle_id}: pos=({self.lat:.6f},{self.lng:.6f}) "
                    f"speed={self.speed_kmh:.1f} target={self._route[self._route_idx]} "
                    f"progress={self._route_idx}/{len(self._route)}"
                )
        else:
            self.speed_kmh = 0.0

        noisy_lat = self.lat + random.uniform(-_NOISE_DEG, _NOISE_DEG)
        noisy_lng = self.lng + random.uniform(-_NOISE_DEG, _NOISE_DEG)

        return {
            "vid": self.vehicle_id,
            "ts": int(time.time() * 1000),
            "lat": round(noisy_lat, 7),
            "lng": round(noisy_lng, 7),
            "hdg": round(self.heading, 1),
            "spd": round(self.speed_kmh, 1),
            "acc": round(self._hdop_base + random.uniform(-0.1, 0.1), 1),
        }

    def _move(self, dt: float) -> None:
        if self._route_idx >= len(self._route): return

        target = self._route[self._route_idx]
        dist_to_target = _distance_m((self.lng, self.lat), target)

        if self._route_idx == len(self._route) - 1 and dist_to_target < 10.0:
            self.speed_kmh = max(self.min_speed, self._target_speed * (dist_to_target / 10.0))
        else:
            diff = self._target_speed - self.speed_kmh
            self.speed_kmh += diff * min(1.0, dt * 0.5)

        speed_ms = self.speed_kmh / 3.6
        step_m = speed_ms * dt

        self.heading = _bearing((self.lng, self.lat), target)

        if step_m >= dist_to_target:
            self.lng, self.lat = target
            self._route_idx += 1
            rem = dt - (dist_to_target / max(speed_ms, 0.01))
            if rem > 0.05: self._move(rem)
        else:
            f = step_m / max(dist_to_target, 0.001)
            self.lng += (target[0] - self.lng) * f
            self.lat += (target[1] - self.lat) * f
