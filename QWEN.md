## Qwen Added Memories
- Project: Port Tracking System for JNPT (Jawaharlal Nehru Port Trust) - Container Terminal Vehicle Tracking
- SESSION HANDOFF - April 8, 2026: Port Tracking System for JNPT container terminal. Fixed: Restored 5 user-drawn lanes (L-MAIN-01, L-MAIN-O2, L-MAIN-02, YARD, birth-main-01), removed Mapping menu, rewrote Historical Replay with lane-following routing, rewrote Job Tracking page with berth↔stack jobs using user's 22 zones, fixed lane graph with zone-to-lane connections, fixed zone save bug (null zone_name). Key files: simulator/jnpt_port.py (endpoint-only merging, zone preservation), frontend/JobTrackingPage.tsx (complete rewrite with Dijkstra lane routing), backend/replay_service.py (lane-following replay), frontend/MappingAdminPage.tsx (zone save fix). Issues to fix tomorrow: 1) Job route path tracing - needs to follow actual lane geometry between nodes, not just straight lines, 2) May need more lanes drawn via Terminal Mapper. Admin key: jnpt-admin. All services run via docker compose up -d from D:\projects\tracking.
- SESSION SUMMARY - April 9, 2026: Railway Deployment Fixes

PROJECT: Port Tracking System (JNPT) deployed on Railway.app

SERVICES STATUS:
- Backend: ✅ Deployed (but DB tables may not be created - need to verify latest commit 41a7e37 deployed)
- Frontend: ✅ Deployed on Railway (nginx config fixed, root directory = frontend/)
- PostgreSQL: ✅ Online
- Redis: ✅ Online
- MQTT: HiveMQ Cloud configured

FIXES APPLIED:
1. Frontend nginx: Fixed "invalid URL prefix" by adding trailing slash to proxy_pass variable (http://backend:8000/)
2. Backend DB init: Created embedded SQL schema (no external .sql files needed for Railway)
3. PostGIS fallback: Railway PostgreSQL doesn't have PostGIS - using JSONB geometry columns instead
4. UUID: Using gen_random_uuid() instead of uuid-ossp extension (built into PG 13+)
5. Each SQL statement runs in isolated transaction to prevent cascade failures

LATEST COMMIT: 41a7e37 - "fix(backend): clean up - single schema with no extension dependencies"
- File: backend/run.py - clean schema with gen_random_uuid() and JSONB
- Frontend: default.conf.template fixed with trailing slash

ENV VARS NEEDED (Frontend):
- VITE_API_URL = https://[backend-url].railway.app/api
- VITE_WS_URL = wss://[backend-url].railway.app/ws

NEXT STEPS (Tomorrow):
1. Verify backend commit 41a7e37 is deployed and tables are created
2. Check frontend is serving correctly with API connection
3. Test the full app (dashboard, tracking, jobs)
4. May need to seed zones data via API after tables are ready

## Current State (as of April 8, 2026):

### What's Built:
1. **Backend (FastAPI)**: MQTT telemetry ingestion, geofencing, map matching, WebSocket broadcasting, TOS integration, gate management, KPI computation, zone/lane CRUD APIs, job management
2. **Frontend (React+TypeScript)**: Live dashboard with MapLibre GL, vehicle tracking, alert feed, KPI bar, replay page (lane-following), admin panel, Terminal Mapper for drawing lanes/zones, Job Tracking page with lane-following route visualization
3. **Simulator (Python)**: ITVs with realistic gate→berth→yard→gate workflow, 13 mobile RTGs, 11 static RTGs, lane-based routing with Dijkstra algorithm, endpoint-only lane merging
4. **Windows Agent (.NET)**: GPS telemetry publisher with offline buffering
5. **Database**: PostgreSQL + TimescaleDB + PostGIS with 22 zones, telemetry, jobs, 5 lanes

### Recent Changes (April 8):
1. Restored 5 user-drawn lanes after accidental deletion
2. Removed Mapping menu - Terminal Mapper is now the only lane/zone creation tool
3. Historical Replay now follows drawn lanes (same algorithm as simulator)
4. Job Tracking page rewritten - berth↔stack jobs, lane-following routes, zone-to-lane connections
5. Fixed zone save bug (null zone_name → falls back to zone_id)
6. Lane graph connects ALL points, zone centers to nearest lane, 15m endpoint merging for true intersections

### Current Issues:
1. Job route may show dashed line when lane graph can't find path (zone not within 500m of any lane)
2. Only 5 lanes exist - more may need to be drawn via Terminal Mapper
3. Path reconstruction uses node coordinates directly - may need lane segment tracing for smoother routes

### Key URLs:
- Frontend: http://localhost:3000
- Job Tracking: http://localhost:3000/jobs
- Terminal Mapper: http://localhost:3000/mapping-admin
- Replay: http://localhost:3000/replay
- Backend API: http://localhost:8000

### Admin Key: `jnpt-admin`

### Docker Compose Services:
- postgres (TimescaleDB + PostGIS)
- redis
- mosquitto (MQTT)
- backend (FastAPI)
- simulator (Python telemetry)
- frontend (React dashboard)
