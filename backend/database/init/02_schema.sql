-- Vehicles table
CREATE TABLE vehicles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) UNIQUE NOT NULL,
    vehicle_type VARCHAR(10) NOT NULL CHECK (vehicle_type IN ('ITV', 'RTG')),
    driver_name VARCHAR(100),
    status VARCHAR(20) DEFAULT 'offline' CHECK (status IN ('moving', 'idle', 'offline', 'alert')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Port zones
CREATE TABLE zones (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    zone_id VARCHAR(30) UNIQUE NOT NULL,
    zone_name VARCHAR(100) NOT NULL,
    zone_type VARCHAR(30) NOT NULL CHECK (zone_type IN ('berth', 'yard', 'parking', 'gate', 'road', 'fuel')),
    geometry GEOMETRY(Polygon, 4326) NOT NULL,
    color VARCHAR(7) DEFAULT '#3388ff',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_zones_geometry ON zones USING GIST(geometry);

-- Telemetry (TimescaleDB hypertable - created in next script)
CREATE TABLE telemetry (
    time TIMESTAMPTZ NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    heading REAL,
    speed REAL DEFAULT 0,
    accuracy REAL,
    zone_id VARCHAR(30),
    point GEOMETRY(Point, 4326)
);

CREATE INDEX idx_telemetry_vehicle ON telemetry (vehicle_id, time DESC);
CREATE INDEX idx_telemetry_point ON telemetry USING GIST(point);

-- TOS Jobs
CREATE TABLE jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_id VARCHAR(30) UNIQUE NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    container_id VARCHAR(20),
    pickup_zone VARCHAR(30) NOT NULL,
    drop_zone VARCHAR(30) NOT NULL,
    status VARCHAR(20) DEFAULT 'assigned' CHECK (status IN ('assigned', 'in_progress', 'completed', 'cancelled')),
    assigned_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    priority INTEGER DEFAULT 1
);

CREATE INDEX idx_jobs_vehicle ON jobs (vehicle_id, status);

-- Alerts
CREATE TABLE alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) NOT NULL,
    alert_type VARCHAR(30) NOT NULL CHECK (alert_type IN ('deviation', 'idle_with_job', 'offline')),
    severity VARCHAR(10) DEFAULT 'high' CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    message TEXT NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);

CREATE INDEX idx_alerts_vehicle ON alerts (vehicle_id, created_at DESC);
CREATE INDEX idx_alerts_active ON alerts (acknowledged, created_at DESC);

-- Zone events (entry/exit)
CREATE TABLE zone_events (
    time TIMESTAMPTZ NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    zone_id VARCHAR(30) NOT NULL,
    event_type VARCHAR(10) NOT NULL CHECK (event_type IN ('enter', 'exit'))
);

CREATE INDEX idx_zone_events_vehicle ON zone_events (vehicle_id, time DESC);
