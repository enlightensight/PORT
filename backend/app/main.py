import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.redis import init_redis, close_redis
from app.services.mqtt_consumer import start_mqtt_consumer
from app.services.alert_engine import start_alert_engine
from app.services.geofence_processor import load_zones
from app.services.job_correlation import load_active_jobs
from app.services.kpi_service import compute_kpis
from app.services.websocket_manager import ws_manager

from app.routers import vehicles, zones, jobs, alerts, replay, kpis, ws, admin, tos, gate, mapping, map_layers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Port Tracking Backend...")
    
    # Initialize Redis (retry on failure)
    try:
        await init_redis()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}. Some features may be limited.")
    
    # Load zones and jobs from database
    try:
        await load_zones()
        await load_active_jobs()
        logger.info("Zones and jobs loaded")
    except Exception as e:
        logger.warning(f"Failed to load zones/jobs: {e}. Will retry later.")
    
    # Start background tasks (they handle their own reconnection)
    mqtt_task = asyncio.create_task(start_mqtt_consumer())
    alert_task = asyncio.create_task(start_alert_engine())
    kpi_task = asyncio.create_task(_kpi_broadcast_loop())
    
    logger.info("Backend ready")
    yield
    
    # Shutdown
    mqtt_task.cancel()
    alert_task.cancel()
    kpi_task.cancel()
    try:
        await close_redis()
    except:
        pass
    logger.info("Backend stopped")


async def _kpi_broadcast_loop():
    """Broadcast KPIs to all WebSocket clients periodically."""
    while True:
        try:
            kpi_data = await compute_kpis()
            await ws_manager.broadcast({"type": "kpis", "data": kpi_data})
        except Exception as e:
            logger.error(f"KPI broadcast error: {e}")
        await asyncio.sleep(5)


app = FastAPI(title="Port Tracking API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(vehicles.router)
app.include_router(zones.router)
app.include_router(jobs.router)
app.include_router(alerts.router)
app.include_router(replay.router)
app.include_router(kpis.router)
app.include_router(ws.router)
app.include_router(admin.router)
app.include_router(mapping.router)
app.include_router(map_layers.router)
app.include_router(tos.router)
app.include_router(gate.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "port-tracking-backend"}
