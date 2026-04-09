from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://tracking:tracking_poc_2026@localhost:5432/port_tracking"
    database_url_sync: str = "postgresql://tracking:tracking_poc_2026@localhost:5432/port_tracking"
    redis_url: str = "redis://localhost:6379/0"
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_use_tls: bool = False
    tos_csv_connector_key: str = "csv_upload"
    tos_api_connector_key: str = "tos_api"
    tos_api_base_url: str | None = None
    tos_api_jobs_path: str = "/jobs"
    tos_api_token: str | None = None
    tos_db_connector_key: str = "tos_db_view"
    tos_db_url: str | None = None
    tos_db_view_name: str | None = None
    map_match_lane_distance_m: float = 60.0
    map_match_grid_fallback_m: float = 30.0
    map_display_snap_threshold_m: float = 30.0
    admin_mapping_key: str = "jnpt-admin"
    gate_slot_duration_minutes: int = 15
    gate_default_gate_id: str = "MAIN"

    # Alert thresholds
    deviation_timeout_sec: int = 180   # 3 minutes
    idle_with_job_timeout_sec: int = 300  # 5 minutes
    offline_timeout_sec: int = 120     # 2 minutes

    # Engine intervals
    alert_check_interval_sec: int = 5
    kpi_update_interval_sec: int = 5

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
