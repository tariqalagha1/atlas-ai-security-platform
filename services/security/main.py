"""Security Intelligence Service — FastAPI application.

Endpoints (under /orgs/{org_id}/):
    GET /posture          — Posture score (0-100) with A+-F grade
    GET /risk             — Aggregated risk analytics
    GET /recommendations  — Prioritized remediation actions
    GET /trends           — Posture trends + findings velocity + remediation rate
    GET /targets/{tid}/assessment — Target-level assessment status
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

from .routes import router as security_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    database.db_pool.init_schema()
    yield


app = FastAPI(
    title="Atlas Security Intelligence Service",
    description="Security posture scoring, risk analytics, recommendations, and trends",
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

app.include_router(security_router)


@app.get("/health")
async def health():
    """Service health check."""
    return {
        "status": "healthy",
        "service": "security",
        "version": "0.1.0",
    }
