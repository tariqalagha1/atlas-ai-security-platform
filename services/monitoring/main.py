"""Monitoring Service — FastAPI application.

Provides:
- Continuous monitoring of registered AI systems
- SHA-256 config hash change detection
- Cron-style scheduler for periodic checks
- Auto-reassessment on config changes
- Posture scoring and aggregation
- Webhook notification stub

Endpoints:
    GET    /health                        — Health check
    POST   /monitoring/baseline           — Store baseline
    GET    /monitoring/baseline/{id}      — Get baseline
    POST   /monitoring/detect             — Run change detection
    POST   /monitoring/run                — Run monitoring checks
    GET    /monitoring/assessments        — List assessments
    POST   /monitoring/assessments        — Trigger assessment
    GET    /monitoring/assessments/{id}   — Get assessment
    GET    /monitoring/posture/{org_id}   — Get posture score
    GET    /monitoring/schedules          — List schedules
    POST   /monitoring/schedules          — Create schedule
    PUT    /monitoring/schedules/{id}     — Update schedule
    DELETE /monitoring/schedules/{id}     — Delete schedule
    POST   /monitoring/webhooks           — Register webhook
    GET    /monitoring/webhooks           — List webhooks
    GET    /monitoring/webhooks/{id}/deliveries — Webhook deliveries
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from packages.shared import database
from packages.shared.audit import audit_logger

from .routes import router as monitoring_router
from .scheduler import scheduler_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle.

    On startup: initializes schema, starts scheduler worker.
    On shutdown: stops scheduler worker.
    """
    database.db_pool.init_schema()
    audit_logger._ensure_table()

    # Ensure monitoring tables exist
    from . import monitor as mon
    mon._ensure_monitoring_tables()

    # Start background scheduler
    scheduler_worker.start()

    yield

    scheduler_worker.stop()


app = FastAPI(
    title="Atlas Monitoring Service",
    description=(
        "Continuous monitoring, change detection, scheduling, and notification "
        "for the AISP Platform."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(monitoring_router)


@app.get("/health")
async def health():
    """Service health check."""
    return {
        "status": "healthy",
        "service": "monitoring",
        "version": "0.1.0",
        "scheduler_running": scheduler_worker._running,
    }
