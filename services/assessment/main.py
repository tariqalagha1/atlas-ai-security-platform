"""Assessment Execution Service — FastAPI application.

CI-0002a: Trigger assessments, status tracking, findings model, API contracts.

Endpoints:
    POST   /orgs/{oid}/targets/{tid}/assessments   — trigger an assessment
    GET    /assessments/{id}                        — status & findings
    GET    /orgs/{oid}/assessments                  — history with filtering
    PATCH  /assessments/{id}/status                 — status transition
    PATCH  /assessments/{id}/findings               — attach findings
    GET    /assessments/queue/depth                 — queue monitoring
    GET    /health                                  — health check
    GET    /audit/events                            — audit log query
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from packages.shared import database
from packages.shared.audit import audit_logger
from packages.shared.rbac import require_admin

from .routes import router as assessment_router
from .queue import get_runner


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle.

    On startup:
    - Initializes database schema (including assessments table)
    - Starts the background assessment runner worker
    """
    database.db_pool.init_schema()
    audit_logger._ensure_table()

    # Ensure assessments table exists
    _ensure_assessments_table()

    # Start background assessment runner
    runner = get_runner()
    runner.start()

    yield

    # Shutdown: stop background runner
    runner.stop()


def _ensure_assessments_table():
    """Create or migrate the assessments table to the CI-0002a schema.

    SQLite-compatible schema matching the Postgres migration 008.
    Handles migration from the old 007 schema (without mission_id).
    """
    try:
        # Check if the old assessments table exists (from migration 007)
        row = database.db_pool.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='assessments'"
        )
        if row:
            # Table exists — check if mission_id column needs adding
            cols = database.db_pool.fetch_all("PRAGMA table_info(assessments)")
            col_names = {c["name"] for c in cols}
            if "mission_id" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN mission_id TEXT"
                )
                # Backfill mission IDs for existing rows
                import uuid as _uuid
                existing = database.db_pool.fetch_all("SELECT id FROM assessments WHERE mission_id IS NULL")
                for r in existing:
                    short = _uuid.uuid4().hex[:8].upper()
                    database.db_pool.execute(
                        "UPDATE assessments SET mission_id = ? WHERE id = ?",
                        (f"AISP-MISSION-{short}", r["id"]),
                    )
            if "org_id" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN org_id TEXT"
                )
            if "evidence_refs" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN evidence_refs TEXT NOT NULL DEFAULT '[]'"
                )
            if "notes" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN notes TEXT NOT NULL DEFAULT ''"
                )
            if "priority" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN priority INTEGER NOT NULL DEFAULT 5"
                )
            if "certified_at" not in col_names:
                database.db_pool.execute(
                    "ALTER TABLE assessments ADD COLUMN certified_at TEXT"
                )
        else:
            # Fresh create with full CI-0002a schema
            _create_assessments_table()
    except Exception:
        # Table may already exist in full form
        try:
            _create_assessments_table()
        except Exception:
            pass


def _create_assessments_table():
    """Create the assessments table with the current schema."""
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id TEXT PRIMARY KEY,
            mission_id TEXT NOT NULL UNIQUE,
            target_id TEXT NOT NULL,
            org_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'QUEUED'
                CHECK (status IN ('QUEUED','RUNNING','COMPLETED','CERTIFIED','FAILED')),
            modules TEXT NOT NULL DEFAULT '[]',
            findings TEXT NOT NULL DEFAULT '[]',
            evidence_refs TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            priority INTEGER NOT NULL DEFAULT 5,
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            started_at TEXT,
            completed_at TEXT,
            certified_at TEXT,
            FOREIGN KEY (target_id) REFERENCES targets(id) ON DELETE CASCADE,
            FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
        )
    """)
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_assessments_org_id ON assessments(org_id)"
    )
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_assessments_target_id ON assessments(target_id)"
    )
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_assessments_status ON assessments(org_id, status)"
    )
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_assessments_mission_id ON assessments(mission_id)"
    )


app = FastAPI(
    title="Atlas Assessment Execution Service",
    description=(
        "AI Security Posture Assessment Engine — "
        "trigger UAE-compatible assessments, track lifecycle status, "
        "and surface structured security findings."
    ),
    version="0.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(assessment_router)


@app.get("/health")
async def health():
    """Service health check."""
    return {
        "status": "healthy",
        "service": "assessment",
        "version": "0.3.0",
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
