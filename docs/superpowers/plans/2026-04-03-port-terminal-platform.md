# Port Terminal Operations Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the existing tracking POC into a usable port-operations platform with terminal grid intelligence, TOS adapter integration, gate-pass traffic control, richer admin controls, and demo-grade simulation.

**Architecture:** Keep existing MQTT -> FastAPI -> Timescale/PostGIS -> WebSocket -> React path, and add four bounded domains: (1) map intelligence, (2) TOS integration adapter, (3) gate-pass orchestration, (4) operator/admin UX. Preserve backward compatibility with current telemetry and job flows.

**Tech Stack:** FastAPI, PostgreSQL/TimescaleDB/PostGIS, Redis, React 19 + TypeScript + Zustand + MapLibre, Python simulator.

---

### Task 1: Extend Database Domain for Terminal Ops

**Files:**
- Create: `database/init/07_terminal_ops.sql`
- Modify: `database/init/02_schema.sql`

- [ ] Add tables for `tos_connectors`, `tos_sync_runs`, `yard_grid_cells`, `terminal_lanes`, `gate_slots`, `gate_passes`, `gate_events`.
- [ ] Add telemetry enrichment columns for map-matching (`lane_id`, `grid_cell_id`, `lane_distance_m`, `map_confidence`).
- [ ] Add indexes for lane geometry, grid geometry, gate-pass lifecycle queries.

### Task 2: Implement Map Intelligence Service

**Files:**
- Create: `backend/app/services/map_matching.py`
- Modify: `backend/app/services/tracking_engine.py`
- Modify: `backend/app/routers/vehicles.py`

- [ ] Build lane/grid matcher using PostGIS nearest-line and polygon-contains queries.
- [ ] Enrich live telemetry processing with matched lane/grid/confidence.
- [ ] Expose enriched fields through vehicle/breadcrumb APIs.

### Task 3: Implement TOS Adapter Layer

**Files:**
- Create: `backend/app/services/tos_adapter.py`
- Create: `backend/app/routers/tos.py`
- Modify: `backend/app/routers/jobs.py`
- Modify: `backend/app/main.py`

- [ ] Add canonical job model and normalization pipeline.
- [ ] Implement connectors: CSV (fully functional), API/DB-view (configurable + safe validation path).
- [ ] Persist sync runs and expose connector health/status endpoints.

### Task 4: Implement Gate-Pass & Queue APIs

**Files:**
- Create: `backend/app/routers/gate.py`
- Create: `backend/app/services/gate_service.py`
- Modify: `backend/app/services/kpi_service.py`
- Modify: `backend/app/main.py`

- [ ] Add slot planning and pass lifecycle endpoints (`issued`, `checked_in`, `loaded`, `checked_out`, `cancelled`).
- [ ] Add gate queue summary endpoint for dashboard.
- [ ] Extend KPI payload with gate throughput and queue metrics.

### Task 5: Upgrade Admin Panel for Operations Control

**Files:**
- Modify: `frontend/src/pages/AdminPage.tsx`
- Modify: `frontend/src/types.ts`

- [ ] Add tabs for `TOS Connector` and `Gate Pass` management.
- [ ] Add forms for connector config + sync trigger.
- [ ] Add pass create/update flows and queue status visibility.

### Task 6: Upgrade Dashboard for Gate + Map Intelligence

**Files:**
- Create: `frontend/src/components/layout/GateOpsBar.tsx`
- Modify: `frontend/src/components/layout/KPIBar.tsx`
- Modify: `frontend/src/components/panels/VehicleDetailPanel.tsx`
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/hooks/useWebSocket.ts`

- [ ] Show gate queue stats and throughput in live dashboard.
- [ ] Show matched lane/grid/confidence in vehicle detail.
- [ ] Handle expanded KPI payload while preserving existing behavior.

### Task 7: Extend Simulator for Client Showcase

**Files:**
- Modify: `simulator/simulator/scenario_manager.py`
- Modify: `simulator/simulator/main.py`

- [ ] Add gate-flow scenario (inbound queue buildup and release).
- [ ] Add predictable delay/deviation windows for alert demo reliability.
- [ ] Keep existing 5 ITVs + 2 RTGs behavior for continuity.

### Task 8: Add Tests and Verification

**Files:**
- Create: `backend/tests/test_tos_adapter.py`
- Create: `backend/tests/test_map_matching.py`
- Create: `backend/tests/test_gate_service.py`
- Create: `backend/tests/conftest.py`

- [ ] Add unit tests for CSV normalization and connector validation.
- [ ] Add map-matching edge-case tests (no lane, near lane, inside grid).
- [ ] Add gate lifecycle and queue calculation tests.
- [ ] Run backend tests, frontend build, and simulator import checks before completion.
