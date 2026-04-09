"""
Simulator entry point.

Creates ITVs and RTGs, connects to the MQTT broker,
and publishes telemetry every 2 seconds.

ITVs enter from the gate, complete a job (berth ↔ yard), and exit.
When an ITV departs, a new one spawns at the gate after a delay.
RTGs operate in their assigned yard blocks.
"""

from __future__ import annotations

import json
import logging
import os
import random
import signal
import ssl
import sys
import time

import paho.mqtt.client as mqtt

from . import jnpt_port
from .scenario_manager import ScenarioManager
from .vehicle_sim import VehicleSim

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("simulator")

# ── Configuration ─────────────────────────────────────────────────────────

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USERNAME = os.environ.get("MQTT_USERNAME", None)
MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD", None)
MQTT_USE_TLS = os.environ.get("MQTT_USE_TLS", "false").lower() == "true"
PUBLISH_INTERVAL = 2.0
STARTUP_DELAY = 1.0
SCENARIO_PROFILE = os.environ.get("SCENARIO_PROFILE", "client_demo").strip().lower()

# ITV fleet configuration
MAX_ACTIVE_ITVS = 5  # Maximum ITVs in terminal at once
TOTAL_ITV_POOL = 10  # Total ITV identifiers to cycle through
ITV_SPAWN_DELAY_RANGE = (5, 15)  # Seconds before new ITV spawns after one departs

# ── Vehicle definitions ───────────────────────────────────────────────────

# ITV pool: 10 vehicles that will cycle through the terminal
ITV_IDS = [f"ITV-{i:03d}" for i in range(1, TOTAL_ITV_POOL + 1)]

# RTGs: Mobile units that move within yard blocks
MOBILE_RTGS = [
    ("RTG-01", (72.954136, 18.950858)),
    ("RTG-02", (72.953839, 18.951035)),
    ("RTG-03", (72.953464, 18.951878)),
    ("RTG-04", (72.953558, 18.952074)),
    ("RTG-05", (72.952248, 18.952349)),
    ("RTG-06", (72.952426, 18.952680)),
    ("RTG-07", (72.950871, 18.952819)),
    ("RTG-08", (72.950515, 18.952701)),
    ("RTG-09", (72.950077, 18.952467)),
    ("RTG-10", (72.950098, 18.953128)),
    ("RTG-11", (72.949583, 18.952889)),
    ("RTG-12", (72.949494, 18.953982)),
    ("RTG-13", (72.949097, 18.953779)),
]

# Static RTGs: Fixed units that don't move
STATIC_RTGS = [
    ("RTG-STATIC-01", (72.949684, 18.955019)),
    ("RTG-STATIC-02", (72.949906, 18.954776)),
    ("RTG-STATIC-03", (72.950529, 18.954895)),
    ("RTG-STATIC-04", (72.951077, 18.955149)),
    ("RTG-STATIC-05", (72.950941, 18.954222)),
    ("RTG-STATIC-06", (72.951070, 18.955172)),
    ("RTG-STATIC-07", (72.951673, 18.955065)),
    ("RTG-STATIC-08", (72.951424, 18.953935)),
    ("RTG-STATIC-09", (72.952439, 18.953453)),
    ("RTG-STATIC-10", (72.952793, 18.953494)),
    ("RTG-STATIC-11", (72.953382, 18.953986)),
]

# ── Globals for clean shutdown ────────────────────────────────────────────

_running = True
_itv_index = 0  # Tracks which ITV ID to use next from the pool
_itv_spawn_queue: dict[str, float] = {}  # vid -> time when it should spawn

# ── MQTT callbacks ────────────────────────────────────────────────────────

def _on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        logger.info("Connected to MQTT broker at %s:%s", MQTT_HOST, MQTT_PORT)
    else:
        logger.error("MQTT connection failed: %s", reason_code)

def _on_disconnect(client, userdata, flags, reason_code, properties):
    if reason_code != 0:
        logger.warning("Unexpected MQTT disconnect (rc=%s), will reconnect...", reason_code)

def sync_mapping():
    """Fetch lanes and zones from backend and update jnpt_port network."""
    import requests
    try:
        headers = {"X-Admin-Key": "jnpt-admin"}
        
        # 1. Sync Lanes (primary routing data)
        l_resp = requests.get("http://backend:8000/api/admin/mapping/lanes", headers=headers, timeout=5)
        lanes_loaded = False
        if l_resp.ok:
            lanes = l_resp.json()
            if lanes and len(lanes) >= 3:  # Need at least a few lanes for a useful network
                jnpt_port.reload_network_from_db(lanes)
                logger.info(f"Synchronized {len(lanes)} lanes for routing graph")
                lanes_loaded = True
            else:
                logger.warning(f"Only {len(lanes)} lanes found, using built-in road network")
        else:
            logger.warning("Failed to fetch lanes from backend, using built-in road network")
        
        # 2. Sync Zones
        z_resp = requests.get("http://backend:8000/api/zones", timeout=5)
        if z_resp.ok:
            zones = z_resp.json()
            if zones:
                jnpt_port.reload_zones_from_db(zones)
                logger.info(f"Synchronized {len(zones)} zones")
        
        # 3. If lanes weren't loaded, build default road network
        if not lanes_loaded:
            jnpt_port.build_default_road_network()
            logger.info("Built default road network (insufficient lane data)")
    
    except Exception as e:
        logger.warning(f"Failed to sync mapping: {e}")
        jnpt_port.build_default_road_network()


def _create_itv_simulator(vehicle_id: str) -> VehicleSim:
    """Create an ITV simulator starting at the gate."""
    gate_center = jnpt_port.get_zone_center("GATE-MAIN")
    lng, lat = gate_center[0], gate_center[1]
    
    sim = VehicleSim(vehicle_id, "itv", start_lng=lng, start_lat=lat)
    logger.info(f"Created {vehicle_id} (ITV) at GATE-MAIN ({lat:.6f}, {lng:.6f})")
    return sim


def _spawn_itv(vehicles: dict, scenario: ScenarioManager, vehicle_id: str, mqtt_client) -> None:
    """Spawn a new ITV at the gate and add it to the scenario."""
    sim = _create_itv_simulator(vehicle_id)
    vehicles[vehicle_id] = sim
    scenario.add_itv(vehicle_id, sim)
    
    # Publish initial telemetry
    telemetry = sim.update(0)
    topic = f"port/jnpt/itv/{vehicle_id}/telemetry"
    mqtt_client.publish(topic, json.dumps(telemetry), qos=1)
    logger.info(f"[{vehicle_id}] Spawned at gate, waiting for job assignment")


# ── Main ──────────────────────────────────────────────────────────────────

def main() -> None:
    global _running, _itv_index

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("Waiting %.0f seconds for backend services to be ready...", STARTUP_DELAY)
    time.sleep(STARTUP_DELAY)

    # ── Connect to MQTT ─────────────────────────────────────────────
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = _on_connect
    client.on_disconnect = _on_disconnect

    # Set username/password if provided
    if MQTT_USERNAME and MQTT_PASSWORD:
        client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
    
    # Configure TLS if enabled
    if MQTT_USE_TLS:
        client.tls_set(
            ca_certs=None,
            certfile=None,
            keyfile=None,
            cert_reqs=ssl.CERT_NONE,
            tls_version=ssl.PROTOCOL_TLS,
            ciphers=None
        )
        client.tls_insecure_set(True)

    logger.info("Connecting to MQTT broker at %s:%s (TLS: %s)...", MQTT_HOST, MQTT_PORT, MQTT_USE_TLS)
    try:
        client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    except Exception as exc:
        logger.error("Failed to connect to MQTT broker: %s", exc)
        sys.exit(1)

    client.loop_start()

    # ── Sync mapping data from backend ───────────────────────────────
    sync_mapping()

    # ── Create vehicles ──────────────────────────────────────────────
    vehicles: dict[str, VehicleSim] = {}

    # Create initial batch of ITVs (up to MAX_ACTIVE_ITVS)
    initial_itvs = ITV_IDS[:MAX_ACTIVE_ITVS]
    _itv_index = len(initial_itvs)

    for vid in initial_itvs:
        sim = _create_itv_simulator(vid)
        vehicles[vid] = sim
        
        # Publish initial telemetry
        telemetry = sim.update(0)
        topic = f"port/jnpt/itv/{vid}/telemetry"
        client.publish(topic, json.dumps(telemetry), qos=1)

    # Create RTGs
    for vid, coords in MOBILE_RTGS:
        lng, lat = coords
        sim = VehicleSim(vid, "rtg", start_lng=lng, start_lat=lat)
        vehicles[vid] = sim
        logger.info(f"Created {vid} (RTG mobile) at ({lat:.6f}, {lng:.6f})")
        
        telemetry = sim.update(0)
        topic = f"port/jnpt/rtg/{vid}/telemetry"
        client.publish(topic, json.dumps(telemetry), qos=1)

    # Create Static RTGs
    for vid, coords in STATIC_RTGS:
        lng, lat = coords
        sim = VehicleSim(vid, "rtg", start_lng=lng, start_lat=lat)
        vehicles[vid] = sim
        sim.force_idle()  # Static RTGs don't move
        logger.info(f"Created {vid} (RTG static) at ({lat:.6f}, {lng:.6f})")
        
        telemetry = sim.update(0)
        topic = f"port/jnpt/rtg/{vid}/telemetry"
        client.publish(topic, json.dumps(telemetry), qos=1)

    # ── Create scenario manager ──────────────────────────────────────
    scenario = ScenarioManager(vehicles, profile=SCENARIO_PROFILE)
    logger.info(
        "Scenario manager initialized: %d ITVs, %d RTGs (profile=%s)",
        scenario.get_active_itv_count(),
        len(scenario._rtg_states),
        SCENARIO_PROFILE,
    )

    # ── Main loop ────────────────────────────────────────────────────
    cycle = 0
    while _running:
        t0 = time.time()
        now = time.time()

        # Check for departed ITVs and spawn replacements
        departed_itvs = [vid for vid in scenario._itv_states if scenario.is_departed(vid)]
        for vid in departed_itvs:
            # Remove departed ITV
            scenario.remove_itv(vid)
            if vid in vehicles:
                del vehicles[vid]
            logger.info(f"[{vid}] Removed from simulation")
            
            # Schedule replacement spawn
            delay = random.uniform(*ITV_SPAWN_DELAY_RANGE)
            _itv_spawn_queue[vid] = now + delay
        
        # Spawn scheduled ITVs
        spawned = []
        for vid, spawn_time in _itv_spawn_queue.items():
            if now >= spawn_time and scenario.get_active_itv_count() < MAX_ACTIVE_ITVS:
                # Get next available ITV ID from pool
                if _itv_index < len(ITV_IDS):
                    new_vid = ITV_IDS[_itv_index]
                    _itv_index += 1
                    
                    _spawn_itv(vehicles, scenario, new_vid, client)
                    spawned.append(vid)
                else:
                    # Reset pool index to reuse IDs
                    _itv_index = 0
        
        for vid in spawned:
            del _itv_spawn_queue[vid]

        # Tick scenario logic
        scenario.tick()

        # Publish telemetry for all vehicles
        for vid, sim in vehicles.items():
            telemetry = sim.update(PUBLISH_INTERVAL)
            vtype = sim.vehicle_type
            topic = f"port/jnpt/{vtype}/{vid}/telemetry"
            payload = json.dumps(telemetry, separators=(",", ":"))
            client.publish(topic, payload, qos=1)

        # Periodic status logging and mapping sync
        cycle += 1
        if cycle % 15 == 0:
            sync_mapping()
            moving = sum(1 for s in vehicles.values() if s.speed_kmh > 0.5)
            logger.info(
                "Cycle %d: %d/%d vehicles moving | "
                "ITVs active: %d | Jobs completed: %d | "
                "Graph: %s  (elapsed %.0fs)",
                cycle, moving, len(vehicles),
                scenario.get_active_itv_count(),
                scenario.get_completed_jobs_count(),
                jnpt_port.get_graph_stats(),
                time.time() - scenario._start_time,
            )

        elapsed = time.time() - t0
        sleep_time = max(0, PUBLISH_INTERVAL - elapsed)
        time.sleep(sleep_time)

    # ── Shutdown ─────────────────────────────────────────────────────
    client.loop_stop()
    client.disconnect()
    logger.info("Simulator stopped.")


def _handle_signal(signum, frame):
    global _running
    logger.info("Received signal %s, shutting down...", signum)
    _running = False


if __name__ == "__main__":
    main()
