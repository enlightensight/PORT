-- Terminal operations extensions: TOS connectors, map intelligence, gate orchestration

-- Enriched telemetry fields populated by map-matching service
ALTER TABLE telemetry
    ADD COLUMN IF NOT EXISTS lane_id VARCHAR(50),
    ADD COLUMN IF NOT EXISTS grid_cell_id VARCHAR(50),
    ADD COLUMN IF NOT EXISTS lane_distance_m REAL,
    ADD COLUMN IF NOT EXISTS map_confidence REAL;

CREATE INDEX IF NOT EXISTS idx_telemetry_lane ON telemetry (lane_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_telemetry_grid_cell ON telemetry (grid_cell_id, time DESC);

-- External TOS connector catalog
CREATE TABLE IF NOT EXISTS tos_connectors (
    connector_key VARCHAR(64) PRIMARY KEY,
    connector_type VARCHAR(20) NOT NULL CHECK (connector_type IN ('csv', 'api', 'db_view')),
    display_name VARCHAR(100) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_status VARCHAR(32),
    last_error TEXT,
    last_sync_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- TOS sync execution audit
CREATE TABLE IF NOT EXISTS tos_sync_runs (
    id VARCHAR(40) PRIMARY KEY,
    connector_key VARCHAR(64) NOT NULL REFERENCES tos_connectors(connector_key) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'failed', 'partial', 'skipped')),
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    imported_rows INTEGER NOT NULL DEFAULT 0,
    message TEXT,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_tos_sync_runs_connector_started
    ON tos_sync_runs (connector_key, started_at DESC);

-- Lane network for snap-to-lane map matching
CREATE TABLE IF NOT EXISTS terminal_lanes (
    lane_id VARCHAR(50) PRIMARY KEY,
    lane_name VARCHAR(100),
    lane_type VARCHAR(30) NOT NULL DEFAULT 'road',
    one_way BOOLEAN NOT NULL DEFAULT false,
    speed_limit_kmh INTEGER DEFAULT 20,
    geometry GEOMETRY(LineString, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_terminal_lanes_geometry
    ON terminal_lanes USING GIST (geometry);

-- Yard grid cells (block/row/bay granularity)
CREATE TABLE IF NOT EXISTS yard_grid_cells (
    grid_cell_id VARCHAR(50) PRIMARY KEY,
    zone_id VARCHAR(30),
    block_code VARCHAR(20),
    row_code VARCHAR(20),
    bay_code VARCHAR(20),
    geometry GEOMETRY(Polygon, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_yard_grid_cells_geometry
    ON yard_grid_cells USING GIST (geometry);

CREATE INDEX IF NOT EXISTS idx_yard_grid_cells_zone
    ON yard_grid_cells (zone_id, block_code, row_code, bay_code);

-- Gate slots for traffic planning
CREATE TABLE IF NOT EXISTS gate_slots (
    slot_id VARCHAR(64) PRIMARY KEY,
    gate_id VARCHAR(30) NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'open', 'closed', 'blocked')),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_gate_slots_gate_start
    ON gate_slots (gate_id, slot_start DESC);

-- Gate pass lifecycle per vehicle/job
CREATE TABLE IF NOT EXISTS gate_passes (
    pass_id VARCHAR(40) PRIMARY KEY,
    vehicle_id VARCHAR(20) NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    job_id VARCHAR(30),
    container_id VARCHAR(30),
    gate_id VARCHAR(30) NOT NULL,
    slot_id VARCHAR(64) REFERENCES gate_slots(slot_id),
    lane_id VARCHAR(50),
    direction VARCHAR(10) NOT NULL DEFAULT 'inbound' CHECK (direction IN ('inbound', 'outbound')),
    status VARCHAR(20) NOT NULL DEFAULT 'issued' CHECK (status IN ('issued', 'checked_in', 'loaded', 'checked_out', 'cancelled')),
    issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    checked_in_at TIMESTAMPTZ,
    loaded_at TIMESTAMPTZ,
    checked_out_at TIMESTAMPTZ,
    cancelled_at TIMESTAMPTZ,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_gate_passes_gate_status_issued
    ON gate_passes (gate_id, status, issued_at DESC);

CREATE INDEX IF NOT EXISTS idx_gate_passes_vehicle_issued
    ON gate_passes (vehicle_id, issued_at DESC);

-- Gate event stream (status transitions and operational events)
CREATE TABLE IF NOT EXISTS gate_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    pass_id VARCHAR(40) NOT NULL REFERENCES gate_passes(pass_id) ON DELETE CASCADE,
    gate_id VARCHAR(30) NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    event_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor VARCHAR(100),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_gate_events_pass_time
    ON gate_events (pass_id, event_at DESC);
