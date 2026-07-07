"""Targets Service — FastAPI application.

Endpoints:
    GET    /health                — Health check
    GET    /targets               — List/search targets
    POST   /targets               — Register new AI system
    GET    /targets/{id}          — Get target details
    PUT    /targets/{id}          — Update target
    POST   /targets/{id}/archive  — Archive target
    DELETE /targets/{id}          — Delete target (admin only)
    POST   /targets/search        — Advanced search
    GET    /audit/events          — Query audit log
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import Depends, FastAPI, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from packages.shared import database
from packages.shared.audit import audit_logger
from packages.shared.rbac import require_admin

from .routes import router as targets_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    database.db_pool.init_schema()
    audit_logger._ensure_table()
    yield


app = FastAPI(
    title="Atlas Targets Service",
    description="AI System Target Registry — register, search, update, and archive AI systems",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(targets_router)


@app.get("/health")
async def health():
    """Service health check."""
    return {
        "status": "healthy",
        "service": "targets",
        "version": "0.2.0",
    }


@app.get("/audit/events")
async def get_audit_events(
    request: Request,
    resource_type: str | None = Query(default=None),
    resource_id: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    _admin: dict = Depends(require_admin()),
):
    """Query audit events (admin only)."""
    events = audit_logger.get_events(
        resource_type=resource_type,
        resource_id=resource_id,
        user_id=user_id,
        action=action,
        limit=limit,
    )
    return {"events": events, "total": len(events)}
