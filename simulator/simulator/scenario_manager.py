"""
Scenario manager -- realistic terminal operations workflow.

ITV Lifecycle: Gate entry → Job assigned → Berth (pickup) → Yard/RTG (drop) → Gate exit
RTGs: Move along container rows in their assigned yard blocks
Static RTGs: Remain fixed at seed coordinates
"""

from __future__ import annotations

import logging
import random
import time
from typing import Dict, List, Optional, Tuple

from . import jnpt_port
from .vehicle_sim import VehicleSim

logger = logging.getLogger("simulator")

# ── Terminal configuration ────────────────────────────────────────────────

# RTGs assigned to specific yard blocks (realistic terminal layout)
RTG_YARD_ASSIGNMENTS: Dict[str, str] = {
    "RTG-01": "STACK-A1-1",
    "RTG-02": "STACK-A1-1",
    "RTG-03": "STACK-A1-1",
    "RTG-04": "STACK-A1-2",
    "RTG-05": "STACK-A1-2",
    "RTG-06": "STACK-A1-2",
    "RTG-07": "STACK-A1-3",
    "RTG-08": "STACK-A1-3",
    "RTG-09": "STACK-A1-3",
    "RTG-10": "STACK-A1-1",
    "RTG-11": "STACK-A1-2",
    "RTG-12": "STACK-A1-3",
    "RTG-13": "STACK-A1-1",
}

# Static RTGs don't move
STATIC_RTGS = {
    "RTG-STATIC-01", "RTG-STATIC-02", "RTG-STATIC-03", "RTG-STATIC-04",
    "RTG-STATIC-05", "RTG-STATIC-06", "RTG-STATIC-07", "RTG-STATIC-08",
    "RTG-STATIC-09", "RTG-STATIC-10", "RTG-STATIC-11",
}

# Berths where containers are loaded/unloaded from vessels
BERTH_ZONES = [z for z in jnpt_port.ZONE_POLYGONS.keys() if "BERTH" in z]

# Yard blocks where containers are stacked
YARD_ZONES = [z for z in jnpt_port.ZONE_POLYGONS.keys() if "STACK" in z]

# Gate zone
GATE_ZONE = "GATE-MAIN"
PARKING_ZONE = "PARKING"

# Container ID generator
_container_counter = 10000


def _generate_container_id() -> str:
    global _container_counter
    _container_counter += 1
    return f"CNTR-{_container_counter}"


def _get_available_rtgs(yard_block: str) -> List[str]:
    """Get RTGs assigned to a specific yard block."""
    return [rtg for rtg, block in RTG_YARD_ASSIGNMENTS.items() if block == yard_block]


def _generate_job() -> dict:
    """Generate a realistic container transport job.
    
    Import job: Container arrives at berth, needs to be moved to yard stack.
    Export job: Container from yard stack needs to be moved to berth for loading.
    """
    direction = random.choice(["import", "export"])
    
    if direction == "import":
        berth = random.choice(BERTH_ZONES)
        yard = random.choice(YARD_ZONES)
        rtgs = _get_available_rtgs(yard)
        rtg = random.choice(rtgs) if rtgs else "RTG-01"
        
        return {
            "direction": "import",
            "pickup_zone": berth,       # Pick up from berth (vessel)
            "drop_zone": yard,          # Drop at yard stack
            "rtg_assigned": rtg,        # Specific RTG at yard
            "container_id": _generate_container_id(),
        }
    else:
        yard = random.choice(YARD_ZONES)
        berth = random.choice(BERTH_ZONES)
        rtgs = _get_available_rtgs(yard)
        rtg = random.choice(rtgs) if rtgs else "RTG-01"
        
        return {
            "direction": "export",
            "pickup_zone": yard,        # Pick up from yard stack
            "drop_zone": berth,         # Drop at berth (vessel)
            "rtg_assigned": rtg,        # Specific RTG at yard
            "container_id": _generate_container_id(),
        }


class _ITVState:
    """Tracks the state of a single ITV through its terminal lifecycle."""
    
    def __init__(self, sim: VehicleSim) -> None:
        self.sim = sim
        self.phase: str = "arriving"  # See phases below
        self.job: Optional[dict] = None
        self.wait_until: float = 0.0
        self.arrival_time: float = time.time()
        
        # Job tracking
        self.job_id: str = ""
        self.container_loaded: bool = False
        self.container_unloaded: bool = False
    
    def __repr__(self) -> str:
        return f"<ITV {self.sim.vehicle_id} phase={self.phase} job={self.job_id}>"


class _RTGState:
    """Tracks the state of a mobile RTG."""
    
    def __init__(self, sim: VehicleSim) -> None:
        self.sim = sim
        self.yard_block: str = RTG_YARD_ASSIGNMENTS.get(sim.vehicle_id, "STACK-A1-1")
        self.base_lng: float = sim.lng
        self.base_lat: float = sim.lat
        self.direction: int = 1
        self.move_count: int = 0


class ScenarioManager:
    """Orchestrates realistic terminal vehicle behavior."""
    
    def __init__(self, vehicles: Dict[str, VehicleSim], profile: str = "client_demo") -> None:
        self._vehicles = vehicles
        self._itv_states: Dict[str, _ITVState] = {}
        self._rtg_states: Dict[str, _RTGState] = {}
        self._start_time = time.time()
        self._job_counter = 0
        
        self._initialize_states()
        logger.info(f"ScenarioManager initialized: {len(self._itv_states)} ITVs, {len(self._rtg_states)} RTGs")
    
    def _initialize_states(self) -> None:
        """Create state objects for all vehicles."""
        for vid, sim in self._vehicles.items():
            if vid in STATIC_RTGS:
                sim.force_idle()
                continue
            
            if sim.vehicle_type == "rtg":
                self._rtg_states[vid] = _RTGState(sim)
                self._assign_rtg_linear_target(self._rtg_states[vid])
            else:
                # ITV starts at gate, waiting to enter
                self._itv_states[vid] = _ITVState(sim)
    
    def tick(self) -> None:
        """Process one simulation tick for all vehicles."""
        for vid, state in list(self._rtg_states.items()):
            self._tick_rtg(state)
        
        for vid, state in list(self._itv_states.items()):
            self._tick_itv(vid, state)
    
    # ── ITV Lifecycle ─────────────────────────────────────────────────
    
    def _tick_itv(self, vid: str, st: _ITVState) -> None:
        """Process one tick for an ITV through its lifecycle phases.
        
        Phase diagram:
        arriving → assigned → to_pickup → at_pickup → to_drop → at_drop → to_gate → departed
        """
        now = time.time()
        
        # Respect wait timers
        if now < st.wait_until:
            return
        
        # If currently moving, don't interfere - let the simulator do its job
        if st.phase in ("to_pickup", "to_drop", "to_gate"):
            if not st.sim.is_idle() and not st.sim.is_at_destination():
                return  # Still moving, wait until destination reached
        
        if st.phase == "arriving":
            # ITV has arrived at gate, waiting for job assignment
            self._assign_job(st)
            st.phase = "assigned"
            logger.info(f"[{vid}] Job assigned: {st.job['direction']} {st.job['container_id']} "
                       f"({st.job['pickup_zone']} → {st.job['drop_zone']}, RTG: {st.job['rtg_assigned']})")
        
        elif st.phase == "assigned":
            # Job assigned, start moving to pickup zone
            self._route_to_zone(st, st.job["pickup_zone"], next_phase="to_pickup")
        
        elif st.phase == "to_pickup":
            # En route to pickup zone - just arrived
            if st.sim.is_at_destination():
                st.phase = "at_pickup"
                st.wait_until = now + random.uniform(12, 25)  # Loading time
                st.container_loaded = True
                logger.info(f"[{vid}] At pickup ({st.job['pickup_zone']}), container {st.job['container_id']} loaded")
        
        elif st.phase == "at_pickup":
            # Container loaded, now route to drop zone
            self._route_to_zone(st, st.job["drop_zone"], next_phase="to_drop")
        
        elif st.phase == "to_drop":
            # En route to drop zone (yard or berth) - just arrived
            if st.sim.is_at_destination():
                st.phase = "at_drop"
                st.wait_until = now + random.uniform(12, 25)  # Unloading time
                st.container_unloaded = True
                logger.info(f"[{vid}] At drop ({st.job['drop_zone']}), container {st.job['container_id']} unloaded")
        
        elif st.phase == "at_drop":
            # Container delivered, job complete. Route to gate to exit.
            self._job_counter += 1
            st.job_id = f"JOB-{self._job_counter:04d}"
            logger.info(f"[{vid}] Job {st.job_id} completed. Returning to gate.")
            self._route_to_zone(st, GATE_ZONE, next_phase="to_gate")
        
        elif st.phase == "to_gate":
            # En route to gate to exit terminal - just arrived
            if st.sim.is_at_destination():
                st.phase = "departed"
                st.wait_until = now + random.uniform(2, 5)  # Gate processing time
                logger.info(f"[{vid}] Exited terminal via gate")
        
        elif st.phase == "departed":
            # ITV has left the terminal - signal main loop to replace it
            st.sim.force_idle()
            # Keep phase as "departed" - main.py will handle replacement
    
    def _assign_job(self, st: _ITVState) -> None:
        """Assign a new container transport job to an ITV."""
        st.job = _generate_job()
        st.container_loaded = False
        st.container_unloaded = False
        st.arrival_time = time.time()
    
    def _route_to_zone(self, st: _ITVState, zone: str, next_phase: str) -> None:
        """Route the ITV to a target zone using the lane-based graph.
        
        If no route is found, log a warning and retry next tick.
        """
        current_zone = self._estimate_current_zone(st.sim)
        route = jnpt_port.get_route(current_zone, zone)
        
        if route:
            st.sim.assign_route(route)
            st.phase = next_phase
            logger.info(f"[{st.sim.vehicle_id}] Phase changed to {next_phase}, route assigned: {len(route)} waypoints")
        else:
            logger.warning(f"[{st.sim.vehicle_id}] No route from {current_zone} to {zone}, retrying...")
            # Stay in current phase, retry next tick
            st.wait_until = time.time() + 2.0
    
    def _estimate_current_zone(self, sim: VehicleSim) -> str:
        """Estimate which zone a vehicle is currently in based on position."""
        best_zone, best_dist = GATE_ZONE, float("inf")
        
        for zone, center in jnpt_port.ZONE_CENTERS.items():
            d = (sim.lat - center[1]) ** 2 + (sim.lng - center[0]) ** 2
            if d < best_dist:
                best_dist = d
                best_zone = zone
        
        return best_zone
    
    def is_departed(self, vid: str) -> bool:
        """Check if an ITV has completed its lifecycle and departed."""
        state = self._itv_states.get(vid)
        return state is not None and state.phase == "departed"
    
    def remove_itv(self, vid: str) -> None:
        """Remove an ITV from the scenario (after departure)."""
        self._itv_states.pop(vid, None)
    
    def add_itv(self, vid: str, sim: VehicleSim) -> None:
        """Add a new ITV to the scenario (arriving at gate)."""
        self._itv_states[vid] = _ITVState(sim)
        logger.info(f"[{vid}] Arrived at gate, waiting for job assignment")
    
    def get_active_itv_count(self) -> int:
        """Get count of ITVs currently in the terminal (not departed)."""
        return len([s for s in self._itv_states.values() if s.phase != "departed"])
    
    def get_completed_jobs_count(self) -> int:
        """Get total number of completed jobs."""
        return self._job_counter
    
    # ── RTG Behavior ──────────────────────────────────────────────────
    
    def _tick_rtg(self, st: _RTGState) -> None:
        """Process one tick for a mobile RTG."""
        if st.sim.is_at_destination():
            st.move_count += 1
            # Occasionally change direction
            if st.move_count % random.randint(3, 8) == 0:
                st.direction *= -1
            self._assign_rtg_linear_target(st)
    
    def _assign_rtg_linear_target(self, st: _RTGState) -> None:
        """Assign a linear movement target for an RTG (simulates crane motion along container rows)."""
        # RTGs move along container rows (small offsets from base position)
        offset_lat = 0.0004 * st.direction
        offset_lng = 0.0002 * st.direction
        target = (st.base_lng + offset_lng, st.base_lat + offset_lat)
        st.sim.assign_route([target])
