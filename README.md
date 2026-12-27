# Port Terminal Tracking

Live tracking of trucks and yard cranes inside a container terminal. Vehicles send GPS positions over MQTT, the backend matches them to lanes, zones and jobs, and a web dashboard shows everything on a map in real time.

The sample data models the JNPT (Nhava Sheva) container terminal, and a built-in simulator generates traffic, so you can try it without any hardware.

> Proof of concept. Read [Before you use it in production](#before-you-use-it-in-production) first.

## What it does

- **Live map** of internal transport vehicles (ITVs) and yard cranes (RTGs), updated over WebSocket
- **Alerts** when a vehicle leaves its route, sits idle with a job, or goes offline
- **Job tracking** between berths and container stacks, with the route drawn along terminal lanes
- **Historical replay** of any vehicle's movement
- **Terminal mapper** to draw lanes, zones and yard grids on the map, or build a lane from a recorded drive
- **Gate operations**: truck passes, time slots and queue summary
- **TOS import**: load jobs from a Terminal Operating System by CSV, with connector settings for API and database sources
- **KPIs** for the whole terminal

## How it fits together

```
Windows agent (GPS) ─┐
                     ├─ MQTT ─► FastAPI backend ─► PostgreSQL + Redis
Simulator ───────────┘                │
                                      └─ REST + WebSocket ─► React dashboard
```

| Folder | What it is | Built with |
|---|---|---|
| `backend/` | API, tracking engine, alerts, replay | Python 3.12, FastAPI, SQLAlchemy |
| `frontend/` | Dashboard and map tools | React 19, TypeScript, Vite, MapLibre GL, Tailwind |
| `simulator/` | Generates vehicle movement | Python, paho-mqtt |
| `agent/` | Tracker for in-vehicle Windows devices | .NET 9 |
| `database/` | Schema, seed data, sample jobs CSV | TimescaleDB, PostGIS |
| `docs/` | Mapping guide and design notes | |

## Run it locally

You need Docker and Node.js 20 or newer.

1. Create a file named `.env` in the project root. (`.env.example` holds the settings for a Railway cloud deployment instead.)

   ```ini
   POSTGRES_USER=tracking
   POSTGRES_PASSWORD=choose-a-password
   POSTGRES_DB=port_tracking
   DATABASE_URL=postgresql+asyncpg://tracking:choose-a-password@postgres:5432/port_tracking
   REDIS_URL=redis://redis:6379/0
   MQTT_HOST=mosquitto
   MQTT_PORT=1883
   ```

2. Start the database, message broker, backend and simulator:

   ```bash
   docker compose up --build postgres redis mosquitto backend simulator
   ```

3. In a second terminal, start the dashboard:

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

4. Open http://localhost:5173. The API documentation is at http://localhost:8000/docs.

To deploy to Railway, see [RAILWAY_DEPLOY.md](RAILWAY_DEPLOY.md).

### Windows agent

```bash
cd agent/PortAgent
dotnet run
```

Set the vehicle ID and MQTT server in `appsettings.json`. `GpsProvider` is `simulated` by default.

### Tests

```bash
cd backend
pip install -r requirements.txt pytest
python -m pytest
```

## Before you use it in production

The defaults are for local demos only:

- The map admin key has a default value that is public in this code. The backend reads `ADMIN_MAPPING_KEY`, but `frontend/src/pages/JobTrackingPage.tsx` and `simulator/simulator/main.py` have the default written in, so change all three.
- Most API routes, including `/api/admin/vehicles`, have no login. Put authentication in front of them.
- The backend accepts requests from any website (CORS `*`), and the bundled Mosquitto broker accepts anonymous clients.

## Contributing

Issues and pull requests are welcome. Code style and commit conventions are in [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE). You can use, change and sell this software, including in commercial products, as long as you keep the copyright notice.

Libraries installed by the project keep their own licenses. This project is not affiliated with or endorsed by JNPT.
