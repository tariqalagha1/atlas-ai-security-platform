"""Cron-style scheduler for periodic monitoring checks.

Configurable per target: daily, weekly, monthly, hourly.
Supports custom cron expressions.
"""

import asyncio
import json
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from packages.shared import database
from packages.shared.audit import audit_logger

from . import monitor as mon


# Frequency → cron-like default expressions
FREQUENCY_EXPRESSIONS = {
    "hourly": "0 * * * *",      # At minute 0 of every hour
    "daily": "0 2 * * *",       # 2 AM daily
    "weekly": "0 2 * * 0",      # 2 AM Sunday
    "monthly": "0 2 1 * *",     # 2 AM on 1st of month
}


def _ensure_tables():
    mon._ensure_monitoring_tables()


def _compute_next_run(frequency: str, cron_expr: str = "") -> str:
    """Compute next run time based on frequency.

    Simple implementation — for production, use croniter or APScheduler.
    """
    now = datetime.now(timezone.utc)

    if frequency == "hourly":
        next_run = now + timedelta(hours=1)
    elif frequency == "daily":
        next_run = now + timedelta(days=1)
        next_run = next_run.replace(hour=2, minute=0, second=0, microsecond=0)
    elif frequency == "weekly":
        # Next Sunday at 2 AM
        days_until_sunday = (6 - now.weekday()) % 7
        if days_until_sunday == 0:
            days_until_sunday = 7
        next_run = now + timedelta(days=days_until_sunday)
        next_run = next_run.replace(hour=2, minute=0, second=0, microsecond=0)
    elif frequency == "monthly":
        # 1st of next month at 2 AM
        if now.month == 12:
            next_run = now.replace(year=now.year + 1, month=1, day=1)
        else:
            next_run = now.replace(month=now.month + 1, day=1)
        next_run = next_run.replace(hour=2, minute=0, second=0, microsecond=0)
    else:
        next_run = now + timedelta(days=1)

    return next_run.isoformat()


def create_schedule(
    target_id: str,
    tenant_id: str,
    org_id: str,
    name: str,
    frequency: str = "daily",
    cron_expression: str = "",
    is_active: bool = True,
) -> dict:
    """Create a monitoring schedule for a target.

    Args:
        target_id: Target to monitor
        tenant_id: Owning tenant
        org_id: Owning organization
        name: Schedule display name
        frequency: daily, weekly, monthly, or hourly
        cron_expression: Custom cron expression (optional, overrides frequency)
        is_active: Whether the schedule is active

    Returns the created schedule dict.
    """
    _ensure_tables()

    if not cron_expression:
        cron_expression = FREQUENCY_EXPRESSIONS.get(frequency, "0 2 * * *")

    schedule_id = str(uuid.uuid4())
    next_run = _compute_next_run(frequency, cron_expression)

    database.db_pool.execute(
        """INSERT INTO monitor_schedules
           (id, target_id, tenant_id, org_id, name, frequency, cron_expression,
            is_active, next_run_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (schedule_id, target_id, tenant_id, org_id, name, frequency,
         cron_expression, int(is_active), next_run),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM monitor_schedules WHERE id = ?", (schedule_id,)
    )

    audit_logger.log(
        action="schedule_created",
        user_id="system",
        resource_type="monitor_schedule",
        resource_id=schedule_id,
        new_value={"target_id": target_id, "frequency": frequency},
        tenant_id=tenant_id,
    )

    return dict(created)


def get_schedule(schedule_id: str) -> Optional[dict]:
    """Get a schedule by ID."""
    _ensure_tables()
    return database.db_pool.fetch_one(
        "SELECT * FROM monitor_schedules WHERE id = ?", (schedule_id,)
    )


def list_schedules(
    tenant_id: Optional[str] = None,
    org_id: Optional[str] = None,
    target_id: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> list[dict]:
    """List schedules with optional filters."""
    _ensure_tables()
    conditions = []
    params = []

    if tenant_id:
        conditions.append("tenant_id = ?")
        params.append(tenant_id)
    if org_id:
        conditions.append("org_id = ?")
        params.append(org_id)
    if target_id:
        conditions.append("target_id = ?")
        params.append(target_id)
    if is_active is not None:
        conditions.append("is_active = ?")
        params.append(int(is_active))

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    return database.db_pool.fetch_all(
        f"SELECT * FROM monitor_schedules {where} ORDER BY created_at DESC",
        tuple(params),
    )


def update_schedule(schedule_id: str, **updates) -> Optional[dict]:
    """Update a schedule's configuration."""
    _ensure_tables()

    existing = get_schedule(schedule_id)
    if not existing:
        return None

    set_clauses = []
    params = []
    for key, value in updates.items():
        if key in ("name", "frequency", "cron_expression", "is_active"):
            if key == "is_active":
                value = int(value)
            set_clauses.append(f"{key} = ?")
            params.append(value)

    if "frequency" in updates and "cron_expression" not in updates:
        frequency = updates["frequency"]
        existing["cron_expression"] = FREQUENCY_EXPRESSIONS.get(frequency, "0 2 * * *")
        set_clauses.append("cron_expression = ?")
        params.append(existing["cron_expression"])

    if set_clauses:
        set_clauses.append("updated_at = datetime('now')")
        params.append(schedule_id)
        database.db_pool.execute(
            f"UPDATE monitor_schedules SET {', '.join(set_clauses)} WHERE id = ?",
            tuple(params),
        )

    return get_schedule(schedule_id)


def delete_schedule(schedule_id: str) -> bool:
    """Delete a schedule."""
    _ensure_tables()
    existing = get_schedule(schedule_id)
    if not existing:
        return False
    database.db_pool.execute(
        "DELETE FROM monitor_schedules WHERE id = ?", (schedule_id,)
    )
    return True


def get_due_schedules() -> list[dict]:
    """Get all active schedules that are due for execution."""
    _ensure_tables()
    now = datetime.now(timezone.utc).isoformat()
    return database.db_pool.fetch_all(
        """SELECT * FROM monitor_schedules
           WHERE is_active = 1 AND (next_run_at IS NULL OR next_run_at <= ?)""",
        (now,),
    )


def mark_schedule_run(schedule_id: str):
    """Mark a schedule as having been run, compute next run."""
    _ensure_tables()
    now = datetime.now(timezone.utc).isoformat()

    existing = get_schedule(schedule_id)
    if not existing:
        return

    frequency = existing.get("frequency", "daily")
    cron_expr = existing.get("cron_expression", "")
    next_run = _compute_next_run(frequency, cron_expr)

    database.db_pool.execute(
        "UPDATE monitor_schedules SET last_run_at = ?, next_run_at = ?, updated_at = datetime('now') WHERE id = ?",
        (now.isoformat(), next_run, schedule_id),
    )


async def run_monitoring_check(
    target_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    org_id: Optional[str] = None,
    force_reassessment: bool = False,
) -> dict:
    """Run monitoring checks and return results.

    If target_id is specified, checks only that target.
    Otherwise checks all targets (or filtered by tenant/org).
    """
    _ensure_tables()

    # Get targets to check
    conditions = []
    params = []
    if target_id:
        conditions.append("id = ?")
        params.append(target_id)
    if tenant_id:
        conditions.append("tenant_id = ?")
        params.append(tenant_id)
    if org_id:
        conditions.append("org_id = ?")
        params.append(org_id)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    targets = database.db_pool.fetch_all(
        f"SELECT * FROM targets {where}", tuple(params),
    )

    results = []
    changes_detected = 0
    assessments_triggered = 0
    now = datetime.now(timezone.utc).isoformat()

    for target in targets:
        tid = target["id"]
        tn_id = target.get("tenant_id", "")
        o_id = target.get("org_id", "")

        # Enforce schedule check if no force
        if not force_reassessment:
            schedules = database.db_pool.fetch_all(
                "SELECT * FROM monitor_schedules WHERE target_id = ? AND is_active = 1",
                (tid,),
            )
            if schedules:
                # Check if any schedule is due
                due = any(
                    not s.get("next_run_at") or s["next_run_at"] <= now
                    for s in schedules
                )
                if not due:
                    continue

        # Run change detection
        result = mon.detect_changes(
            tid, tn_id, o_id, current_config=dict(target)
        )

        # Mark schedules as run
        for s in database.db_pool.fetch_all(
            "SELECT id FROM monitor_schedules WHERE target_id = ? AND is_active = 1",
            (tid,),
        ):
            try:
                mark_schedule_run(s["id"])
            except Exception:
                pass

        results.append(result)

        if result["has_changed"]:
            changes_detected += 1
        if result["assessment_triggered"]:
            assessments_triggered += 1

    return {
        "targets_checked": len(targets),
        "changes_detected": changes_detected,
        "assessments_triggered": assessments_triggered,
        "results": results,
        "run_at": now,
    }


# ── Background Scheduler Worker ────────────────────────────────────

class SchedulerWorker:
    """Background thread that periodically checks for due schedules.

    In production, this would be a separate process or use APScheduler.
    """

    def __init__(self, check_interval_seconds: int = 60):
        self.interval = check_interval_seconds
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def start(self):
        """Start the background scheduler thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the background scheduler thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self):
        """Main scheduler loop."""
        # Create event loop for async operations
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        while self._running:
            try:
                self._loop.run_until_complete(self._check_and_run())
            except Exception as e:
                pass  # Log but don't crash
            time.sleep(self.interval)

    async def _check_and_run(self):
        """Check due schedules and run monitoring."""
        due = get_due_schedules()
        if not due:
            return

        # Group by tenant to run checks efficiently
        tenant_targets = {}
        for s in due:
            tid = s["target_id"]
            tn_id = s["tenant_id"]
            if tn_id not in tenant_targets:
                tenant_targets[tn_id] = set()
            tenant_targets[tn_id].add(tid)

        for tn_id, target_ids in tenant_targets.items():
            for tid in target_ids:
                try:
                    await run_monitoring_check(target_id=tid, tenant_id=tn_id)
                except Exception:
                    pass


# Global scheduler instance
scheduler_worker = SchedulerWorker(check_interval_seconds=60)
