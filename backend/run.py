import os
import asyncio
import sys
import uvicorn

# Embedded database initialization for Railway
DB_INIT_SQL = """
-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS postgis;

-- Vehicles table
CREATE TABLE IF NOT EXISTS vehicles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) UNIQUE NOT NULL,
    vehicle_type VARCHAR(10) NOT NULL CHECK (vehicle_type IN ('ITV', 'RTG')),
    driver_name VARCHAR(100),
    status VARCHAR(20) DEFAULT 'offline' CHECK (status IN ('moving', 'idle', 'offline', 'alert')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Port zones
CREATE TABLE IF NOT EXISTS zones (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    zone_id VARCHAR(30) UNIQUE NOT NULL,
    zone_name VARCHAR(100) NOT NULL,
    zone_type VARCHAR(30) NOT NULL CHECK (zone_type IN ('berth', 'yard', 'parking', 'gate', 'road', 'fuel')),
    geometry GEOMETRY(Polygon, 4326) NOT NULL,
    color VARCHAR(7) DEFAULT '#3388ff',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_zones_geometry ON zones USING GIST(geometry);

-- Telemetry
CREATE TABLE IF NOT EXISTS telemetry (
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

CREATE INDEX IF NOT EXISTS idx_telemetry_vehicle ON telemetry (vehicle_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_telemetry_point ON telemetry USING GIST(point);

-- TOS Jobs
CREATE TABLE IF NOT EXISTS jobs (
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

CREATE INDEX IF NOT EXISTS idx_jobs_vehicle ON jobs (vehicle_id, status);

-- Alerts
CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) NOT NULL,
    alert_type VARCHAR(30) NOT NULL CHECK (alert_type IN ('deviation', 'idle_with_job', 'offline')),
    severity VARCHAR(10) DEFAULT 'high' CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    message TEXT NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_alerts_vehicle ON alerts (vehicle_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_active ON alerts (acknowledged, created_at DESC);

-- Zone events
CREATE TABLE IF NOT EXISTS zone_events (
    time TIMESTAMPTZ NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    zone_id VARCHAR(30) NOT NULL,
    event_type VARCHAR(10) NOT NULL CHECK (event_type IN ('enter', 'exit'))
);

CREATE INDEX IF NOT EXISTS idx_zone_events_vehicle ON zone_events (vehicle_id, time DESC);
"""

# Fallback SQL for when PostGIS is not available
DB_INIT_SQL_NO_POSTGIS = """
-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Vehicles table
CREATE TABLE IF NOT EXISTS vehicles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) UNIQUE NOT NULL,
    vehicle_type VARCHAR(10) NOT NULL CHECK (vehicle_type IN ('ITV', 'RTG')),
    driver_name VARCHAR(100),
    status VARCHAR(20) DEFAULT 'offline' CHECK (status IN ('moving', 'idle', 'offline', 'alert')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Port zones (without PostGIS geometry - use JSON)
CREATE TABLE IF NOT EXISTS zones (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    zone_id VARCHAR(30) UNIQUE NOT NULL,
    zone_name VARCHAR(100) NOT NULL,
    zone_type VARCHAR(30) NOT NULL CHECK (zone_type IN ('berth', 'yard', 'parking', 'gate', 'road', 'fuel')),
    geometry JSONB NOT NULL,
    wkt TEXT,
    color VARCHAR(7) DEFAULT '#3388ff',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Telemetry (without PostGIS geometry)
CREATE TABLE IF NOT EXISTS telemetry (
    time TIMESTAMPTZ NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    heading REAL,
    speed REAL DEFAULT 0,
    accuracy REAL,
    zone_id VARCHAR(30)
);

CREATE INDEX IF NOT EXISTS idx_telemetry_vehicle ON telemetry (vehicle_id, time DESC);

-- TOS Jobs
CREATE TABLE IF NOT EXISTS jobs (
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

CREATE INDEX IF NOT EXISTS idx_jobs_vehicle ON jobs (vehicle_id, status);

-- Alerts
CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_id VARCHAR(20) NOT NULL,
    alert_type VARCHAR(30) NOT NULL CHECK (alert_type IN ('deviation', 'idle_with_job', 'offline')),
    severity VARCHAR(10) DEFAULT 'high' CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    message TEXT NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_alerts_vehicle ON alerts (vehicle_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_active ON alerts (acknowledged, created_at DESC);

-- Zone events
CREATE TABLE IF NOT EXISTS zone_events (
    time TIMESTAMPTZ NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,
    zone_id VARCHAR(30) NOT NULL,
    event_type VARCHAR(10) NOT NULL CHECK (event_type IN ('enter', 'exit'))
);

CREATE INDEX IF NOT EXISTS idx_zone_events_vehicle ON zone_events (vehicle_id, time DESC);
"""

async def init_database():
    """Initialize database tables if they don't exist."""
    try:
        from app.core.database import engine
        from sqlalchemy import text
        
        # Split into individual statements
        statements = [s.strip() for s in DB_INIT_SQL.split(";") if s.strip()]
        
        # Test PostGIS availability
        has_postgis = False
        try:
            async with engine.connect() as conn:
                result = await conn.execute(text("SELECT 1 FROM pg_extension WHERE extname='postgis'"))
                has_postgis = result.fetchone() is not None
        except Exception:
            pass
        
        if not has_postgis:
            print("  ⚠️  PostGIS not available, using fallback schema")
            statements = [s.strip() for s in DB_INIT_SQL_NO_POSTGIS.split(";") if s.strip()]
        
        # Execute each statement in its own transaction
        for stmt in statements:
            try:
                async with engine.begin() as conn:
                    await conn.execute(text(stmt))
            except Exception as e:
                err_msg = str(e).lower()
                if "already exists" in err_msg or "duplicate" in err_msg:
                    pass
                else:
                    print(f"  ⚠️  {e}")
        
        # Create hypertable (TimescaleDB)
        try:
            async with engine.begin() as conn:
                await conn.execute(text("SELECT create_hypertable('telemetry', 'time', if_not_exists => TRUE);"))
        except Exception:
            pass  # May already be a hypertable or not TimescaleDB
        
        print("✅ Database tables initialized")
        return True
    except Exception as e:
        print(f"⚠️  DB init warning: {e}")
        return False

if __name__ == "__main__":
    # Initialize database before starting server
    print("Initializing database...")
    asyncio.run(init_database())
    
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        log_level="info",
    )
