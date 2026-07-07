"""Audit logging for all CRUD operations.

Logs every create, read, update, delete operation with:
  - who (user_id, email)
  - what (action, resource_type, resource_id)
  - when (timestamp)
  - old_value (previous state, for updates/deletes)
  - new_value (new state, for creates/updates)
"""

import json
import time
import threading
from datetime import datetime, timezone
from typing import Any

from . import database


# ── In-memory audit store (for services without a writable audit DB) ──

class AuditLogger:
    """Centralized audit logger.

    Writes to both:
    1. The audit_events table in the database (if available)
    2. An in-memory ring buffer for immediate querying
    """

    def __init__(self, max_in_memory: int = 1000):
        self._lock = threading.Lock()
        self._buffer: list[dict[str, Any]] = []
        self._max = max_in_memory

    def _ensure_table(self):
        """Ensure the audit_events table exists in the database."""
        try:
            database.db_pool.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    user_email TEXT,
                    action TEXT NOT NULL,
                    resource_type TEXT,
                    resource_id TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    ip_address TEXT,
                    user_agent TEXT,
                    tenant_id TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                )
            """)
        except Exception:
            pass  # Table may already exist or DB is read-only

    def log(
        self,
        action: str,
        user_id: str = "system",
        user_email: str = "",
        resource_type: str = "",
        resource_id: str = "",
        old_value: Any = None,
        new_value: Any = None,
        ip_address: str = "",
        user_agent: str = "",
        tenant_id: str = "",
    ) -> dict:
        """Record an audit event.

        Args:
            action: e.g. 'create', 'read', 'update', 'delete', 'login', 'logout'
            user_id: Who performed the action
            user_email: Email of the user
            resource_type: e.g. 'user', 'organization', 'tenant', 'target', 'api_key'
            resource_id: ID of the affected resource
            old_value: Previous state (for updates/deletes)
            new_value: New state (for creates/updates)
            ip_address: Client IP
            user_agent: Client user agent
            tenant_id: Owning tenant

        Returns the audit event dict.
        """
        import uuid

        now = datetime.now(timezone.utc).isoformat()

        old_str = json.dumps(old_value, default=str) if old_value is not None else None
        new_str = json.dumps(new_value, default=str) if new_value is not None else None

        event = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "user_email": user_email,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "old_value": old_str,
            "new_value": new_str,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "tenant_id": tenant_id,
            "created_at": now,
        }

        # In-memory buffer
        with self._lock:
            self._buffer.append(event)
            if len(self._buffer) > self._max:
                self._buffer = self._buffer[-self._max:]

        # Database persistence
        self._ensure_table()
        try:
            database.db_pool.execute(
                """INSERT INTO audit_events
                   (id, user_id, user_email, action, resource_type, resource_id,
                    old_value, new_value, ip_address, user_agent, tenant_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event["id"],
                    event["user_id"],
                    event["user_email"],
                    event["action"],
                    event["resource_type"],
                    event["resource_id"],
                    old_str,
                    new_str,
                    ip_address,
                    user_agent,
                    tenant_id,
                ),
            )
        except Exception:
            pass  # DB may not be available

        return event

    def get_events(
        self,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        """Query audit events from the in-memory buffer.

        Filters are optional; if none provided, returns the most recent events.
        """
        with self._lock:
            events = list(self._buffer)

        if resource_type:
            events = [e for e in events if e["resource_type"] == resource_type]
        if resource_id:
            events = [e for e in events if e["resource_id"] == resource_id]
        if user_id:
            events = [e for e in events if e["user_id"] == user_id]
        if action:
            events = [e for e in events if e["action"] == action]

        return events[-limit:]

    def get_db_events(self, limit: int = 100) -> list[dict]:
        """Query audit events directly from the database."""
        try:
            return database.db_pool.fetch_all(
                "SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        except Exception:
            return []

    def clear(self):
        """Clear the in-memory buffer."""
        with self._lock:
            self._buffer.clear()


# Global audit logger instance
audit_logger = AuditLogger()
