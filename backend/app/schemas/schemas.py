from datetime import datetime
from pydantic import BaseModel


class VehicleState(BaseModel):
    vehicle_id: str
    vehicle_type: str
    driver_name: str | None = None
    status: str = "offline"
    latitude: float | None = None
    longitude: float | None = None
    heading: float | None = None
    speed: float = 0
    accuracy: float | None = None
    zone_id: str | None = None
    lane_id: str | None = None
    grid_cell_id: str | None = None
    lane_distance_m: float | None = None
    map_confidence: float | None = None
    last_update: str | None = None


class ZoneOut(BaseModel):
    zone_id: str
    zone_name: str
    zone_type: str
    color: str
    coordinates: list[list[float]]


class JobOut(BaseModel):
    job_id: str
    vehicle_id: str
    container_id: str | None = None
    pickup_zone: str
    drop_zone: str
    status: str
    assigned_at: str
    priority: int = 1
    started_at: str | None = None
    completed_at: str | None = None


class AlertOut(BaseModel):
    id: str
    vehicle_id: str
    alert_type: str
    severity: str
    message: str
    acknowledged: bool
    created_at: str


class KPIData(BaseModel):
    total_vehicles: int
    active: int
    idle: int
    offline: int
    alerts: int
    avg_job_time_min: float
    gate_queue_length: int = 0
    gate_active_passes: int = 0
    gate_throughput_8h: int = 0
    gate_avg_wait_min: float = 0.0


class TelemetryPoint(BaseModel):
    time: str
    latitude: float
    longitude: float
    heading: float | None = None
    speed: float = 0
    zone_id: str | None = None
    lane_id: str | None = None
    grid_cell_id: str | None = None
    lane_distance_m: float | None = None
    map_confidence: float | None = None


class TosConnectorOut(BaseModel):
    connector_id: str
    connector_name: str
    connector_key: str
    connector_type: str
    enabled: bool
    status: str | None = None
    source_system: str | None = None
    source_path: str | None = None
    source_url: str | None = None
    sync_mode: str | None = None
    poll_interval_minutes: int | None = None
    last_sync_at: str | None = None
    last_sync_status: str | None = None
    last_sync_message: str | None = None
    config: dict | None = None


class TosSyncRunOut(BaseModel):
    id: str
    connector_key: str
    status: str
    started_at: str
    finished_at: str | None = None
    imported_rows: int = 0
    message: str | None = None


class GatePassOut(BaseModel):
    pass_id: str
    gate_pass_id: str
    vehicle_id: str
    job_id: str | None = None
    container_id: str | None = None
    gate_id: str
    slot_id: str | None = None
    gate_slot_id: str | None = None
    scheduled_at: str | None = None
    lane_id: str | None = None
    direction: str
    status: str
    issued_at: str | None = None
    checked_in_at: str | None = None
    loaded_at: str | None = None
    checked_out_at: str | None = None
    cancelled_at: str | None = None
    notes: str | None = None
    queue_position: int | None = None


class GateQueueSummary(BaseModel):
    gate_id: str
    queue_length: int
    active_passes: int
    issued: int
    checked_in: int
    loaded: int
    checked_out: int
    cancelled: int
    throughput_8h: int
    avg_wait_min: float
    next_slot_start: str | None = None


class ReplayData(BaseModel):
    vehicle_id: str
    points: list[TelemetryPoint]
    jobs: list[JobOut]
    zone_events: list[dict]


class WSMessage(BaseModel):
    type: str
    data: dict | list
