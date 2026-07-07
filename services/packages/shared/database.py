"""Database connection pool using a simple context-managed approach.

In production, this would use asyncpg or SQLAlchemy async with connection pooling.
For SPRINT-0001, we provide a lightweight in-memory store pattern that services
can swap for PostgreSQL when the database is available.
"""

import sqlite3
import threading
from contextlib import contextmanager
from typing import Any


class DatabasePool:
    """Thread-safe database connection manager.

    Uses SQLite as a development stand-in for PostgreSQL.
    Swappable to PostgreSQL via psycopg2 connection pooling.
    """

    def __init__(self, db_path: str | None = None):
        import os
        # In Docker/production, use DATABASE_URL env to derive a persistent file path.
        # When DATABASE_URL is a PostgreSQL URL (not SQLite), fall back to a file-based
        # SQLite path so the service works without a real PostgreSQL connection.
        _default = ":memory:"
        _db_url = os.environ.get("DATABASE_URL", "")
        if _db_url and _db_url.startswith("postgres"):
            # No PostgreSQL driver available; use file-based SQLite as stand-in
            _default = os.environ.get("ATLAS_DB_PATH", "/data/atlas.db")
            os.makedirs(os.path.dirname(_default), exist_ok=True)
        self.db_path = db_path or os.environ.get("ATLAS_DB_PATH", _default)
        self._local = threading.local()

    def _get_connection(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA foreign_keys=ON")
        return self._local.conn

    @contextmanager
    def connection(self):
        """Get a database connection as a context manager."""
        conn = self._get_connection()
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise

    @contextmanager
    def cursor(self):
        """Get a database cursor as a context manager with auto-commit."""
        conn = self._get_connection()
        cur = conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()

    def execute(self, sql: str, params: tuple = ()) -> Any:
        """Execute a SQL statement and return the cursor."""
        with self.cursor() as cur:
            cur.execute(sql, params)
            return cur

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        """Execute a query and return all rows as dicts."""
        with self.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
            return [dict(row) for row in rows]

    def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        """Execute a query and return the first row as a dict or None."""
        with self.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row else None

    def init_schema(self):
        """Initialize the database schema (run at startup)."""
        with self.cursor() as cur:
            cur.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    org_id TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS organizations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    owner_id TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (owner_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS org_members (
                    org_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'member',
                    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (org_id, user_id),
                    FOREIGN KEY (org_id) REFERENCES organizations(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS tenants (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    api_key_namespace TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    UNIQUE(org_id, slug)
                );

                CREATE INDEX IF NOT EXISTS idx_tenants_org_id ON tenants(org_id);
                CREATE INDEX IF NOT EXISTS idx_tenants_slug ON tenants(org_id, slug);

                CREATE TABLE IF NOT EXISTS targets (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT '',
                    endpoint_url TEXT NOT NULL DEFAULT '',
                    capabilities TEXT NOT NULL DEFAULT '[]',
                    description TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '[]',
                    classification TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'REGISTERED',
                    created_by TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
                    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_targets_tenant_id ON targets(tenant_id);
                CREATE INDEX IF NOT EXISTS idx_targets_org_id ON targets(org_id);
                CREATE INDEX IF NOT EXISTS idx_targets_status ON targets(status);
                CREATE INDEX IF NOT EXISTS idx_targets_type ON targets(type);
                CREATE INDEX IF NOT EXISTS idx_targets_name_search ON targets(name);
                CREATE INDEX IF NOT EXISTS idx_targets_org_status ON targets(org_id, status);
                CREATE INDEX IF NOT EXISTS idx_targets_created_at ON targets(created_at);

                -- CI-0002: Monitoring tables
                CREATE TABLE IF NOT EXISTS config_hashes (
                    id TEXT PRIMARY KEY,
                    target_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    hash_sha256 TEXT NOT NULL,
                    config_snapshot TEXT NOT NULL DEFAULT '{}',
                    is_baseline INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE INDEX IF NOT EXISTS idx_config_hashes_target ON config_hashes(target_id);

                CREATE TABLE IF NOT EXISTS monitor_schedules (
                    id TEXT PRIMARY KEY,
                    target_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    frequency TEXT NOT NULL DEFAULT 'daily',
                    cron_expression TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    last_run_at TEXT,
                    next_run_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE INDEX IF NOT EXISTS idx_monitor_schedules_target ON monitor_schedules(target_id);

                CREATE TABLE IF NOT EXISTS assessments (
                    id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL DEFAULT '',
                    target_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT '',
                    org_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'QUEUED'
                        CHECK (status IN ('QUEUED','RUNNING','COMPLETED','CERTIFIED','FAILED')),
                    assessment_type TEXT NOT NULL DEFAULT '',
                    modules TEXT NOT NULL DEFAULT '[]',
                    findings TEXT NOT NULL DEFAULT '[]',
                    evidence_refs TEXT NOT NULL DEFAULT '[]',
                    recommendations TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL DEFAULT '',
                    score INTEGER NOT NULL DEFAULT 0,
                    level TEXT NOT NULL DEFAULT '',
                    priority INTEGER NOT NULL DEFAULT 5,
                    created_by TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    started_at TEXT,
                    completed_at TEXT,
                    certified_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_assessments_org_id ON assessments(org_id);
                CREATE INDEX IF NOT EXISTS idx_assessments_target_id ON assessments(target_id);
                CREATE INDEX IF NOT EXISTS idx_assessments_status ON assessments(org_id, status);
                CREATE INDEX IF NOT EXISTS idx_assessments_mission_id ON assessments(mission_id);

                CREATE TABLE IF NOT EXISTS posture_scores (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    target_id TEXT,
                    overall_score INTEGER NOT NULL DEFAULT 0,
                    level TEXT NOT NULL DEFAULT 'UNKNOWN',
                    assessment_count INTEGER NOT NULL DEFAULT 0,
                    finding_count INTEGER NOT NULL DEFAULT 0,
                    critical_count INTEGER NOT NULL DEFAULT 0,
                    high_count INTEGER NOT NULL DEFAULT 0,
                    medium_count INTEGER NOT NULL DEFAULT 0,
                    low_count INTEGER NOT NULL DEFAULT 0,
                    last_assessment_at TEXT,
                    trend TEXT NOT NULL DEFAULT 'stable',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS webhook_configs (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    url TEXT NOT NULL,
                    events TEXT NOT NULL DEFAULT '[]',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    last_triggered_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS webhook_deliveries (
                    id TEXT PRIMARY KEY,
                    webhook_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    idempotency_key TEXT,
                    payload TEXT NOT NULL DEFAULT '{}',
                    response_status INTEGER,
                    status TEXT NOT NULL DEFAULT 'pending',
                    error_message TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 1,
                    response_time_ms INTEGER,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    key_prefix TEXT NOT NULL,
                    tier TEXT NOT NULL DEFAULT 'free',
                    org_id TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    expires_at TEXT NOT NULL,
                    last_used_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON api_keys(key_hash);
                CREATE INDEX IF NOT EXISTS idx_api_keys_org_id ON api_keys(org_id);

                CREATE TABLE IF NOT EXISTS webhook_secrets (
                    webhook_id TEXT PRIMARY KEY,
                    secret_hash TEXT NOT NULL,
                    secret TEXT NOT NULL DEFAULT ''
                );
            """)
            # Ensure secret column exists for migrations from older schema
            try:
                cur.execute(
                    "ALTER TABLE webhook_secrets ADD COLUMN secret TEXT NOT NULL DEFAULT ''"
                )
            except sqlite3.OperationalError:
                pass  # column already exists


# Global pool instance
db_pool = DatabasePool()
