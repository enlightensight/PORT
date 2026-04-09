# Repository Guidelines

## Project Structure & Module Organization
This repository is a multi-service port-tracking stack:
- `frontend/`: React + TypeScript dashboard (`src/components`, `src/pages`, `src/store`).
- `backend/`: FastAPI service (`app/routers`, `app/services`, `app/models`, `app/core`).
- `simulator/`: Python telemetry simulator (`simulator/main.py`, `vehicle_sim.py`).
- `agent/PortAgent/`: .NET Windows telemetry agent (GPS, MQTT, buffering services).
- `database/`: SQL bootstrap scripts in `init/` and sample CSV data in `sample_data/`.
- `docker-compose.yml`: Orchestrates Postgres/Timescale, Redis, Mosquitto, backend, simulator, and frontend.

Ignore build/vendor artifacts in reviews and commits (`frontend/node_modules`, `agent/**/bin`, `agent/**/obj`, `Refference projects/`).

## Build, Test, and Development Commands
- `docker compose up --build`: Build and run the full local stack.
- `docker compose down -v`: Stop services and remove volumes.
- `cd frontend && npm run dev`: Run frontend in Vite dev mode.
- `cd frontend && npm run build`: Type-check (`tsc --noEmit`) and build production assets.
- `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`: Run API locally.
- `cd simulator && pip install -r requirements.txt && python -m simulator.main`: Run simulator locally.
- `cd agent/PortAgent && dotnet run`: Run Windows agent.

## Coding Style & Naming Conventions
- Python: 4-space indentation, `snake_case` for modules/functions, `PascalCase` for classes.
- Frontend: TypeScript strict mode; `PascalCase` components (`DashboardPage.tsx`), `camelCase` vars/functions, hooks prefixed with `use`.
- C#: `PascalCase` types/methods, `camelCase` locals/fields; nullable reference types are enabled.
- Keep modules focused by domain (`routers`, `services`, `models`) and avoid cross-layer shortcuts.

## Testing Guidelines
There are currently no first-party automated test suites checked in. For each change:
- Run service-level checks (`npm run build`, backend startup, simulator run, `dotnet build`/`dotnet run`).
- Validate health/API behavior (`/api/health`) and core UI flows manually.
- Add tests with new features where practical (e.g., `backend/tests/`, `frontend/src/**/*.test.tsx`).

## Commit & Pull Request Guidelines
Git history is not available in this workspace snapshot, so follow a consistent convention:
- Commit format: `type(scope): imperative summary` (e.g., `feat(frontend): add replay filter panel`).
- Keep commits small and single-purpose.
- PRs should include: summary, affected services, config/env changes, manual verification steps, and UI screenshots for frontend updates.
