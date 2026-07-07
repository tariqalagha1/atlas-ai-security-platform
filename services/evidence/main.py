"""Evidence Platform Service — FastAPI application.

Stream D: Immutable evidence chain, explorer, chain-of-custody, correlation.

Endpoints:
    POST   /evidence                  — Submit finding evidence
    GET    /evidence/{evidence_id}    — Retrieve evidence with tamper check
    GET    /evidence                  — List/filter evidence
    POST   /evidence/verify           — Verify evidence integrity
    GET    /evidence/chain/{target_id} — Verify full chain
    GET    /evidence/correlate         — Correlate by finding_id
    GET    /health                     — Health check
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

from .routes import router as evidence_router
from .engine import _ensure_evidence_tables


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle.

    On startup: initializes schema, ensures evidence tables exist.
    On shutdown: (no cleanup needed).
    """
    database.db_pool.init_schema()
    audit_logger._ensure_table()

    # Ensure evidence tables exist
    _ensure_evidence_tables()

    yield


app = FastAPI(
    title="Atlas Evidence Platform Service",
    description=(
        "Immutable evidence chain with cryptographic integrity verification, "
        "chain-of-custody tracking, and finding correlation for the AISP Platform."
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

app.include_router(evidence_router)


@app.get("/health")
async def health():
    """Service health check."""
    return {
        "status": "healthy",
        "service": "evidence",
        "version": "0.1.0",
    }
