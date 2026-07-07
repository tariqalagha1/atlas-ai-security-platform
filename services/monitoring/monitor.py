"""Monitoring engine: SHA-256 config hash comparison and change detection.

Stores baselines on target registration, compares current config to detect drift,
triggers auto-reassessment on mismatch.
"""

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from packages.shared import database
from packages.shared.audit import audit_logger


def _ensure_monitoring_tables():
    """Create monitoring-related tables if they don't exist."""
    database.db_pool.execute("""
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
        )
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_config_hashes_target
        ON config_hashes(target_id)
    """)
    database.db_pool.execute("""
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
        )
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_monitor_schedules_target
        ON monitor_schedules(target_id)
    """)
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id TEXT PRIMARY KEY,
            target_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL,
            org_id TEXT NOT NULL,
            assessment_type TEXT NOT NULL DEFAULT 'security-decision-tree',
            status TEXT NOT NULL DEFAULT 'pending',
            score INTEGER NOT NULL DEFAULT 0,
            level TEXT NOT NULL DEFAULT '',
            findings TEXT NOT NULL DEFAULT '[]',
            recommendations TEXT NOT NULL DEFAULT '[]',
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            completed_at TEXT
        )
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_assessments_target
        ON assessments(target_id)
    """)
    database.db_pool.execute("""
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
        )
    """)
    database.db_pool.execute("""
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
        )
    """)
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS webhook_deliveries (
            id TEXT PRIMARY KEY,
            webhook_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload TEXT NOT NULL DEFAULT '{}',
            response_status INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            error_message TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)


def compute_config_hash(config: dict) -> str:
    """Compute SHA-256 hash of a config dictionary.

    Uses sorted keys for deterministic ordering.
    """
    canonical = json.dumps(config, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def store_baseline(target_id: str, tenant_id: str, org_id: str,
                   config_snapshot: dict) -> dict:
    """Store a baseline config hash for a target.

    Sets is_baseline=True. Previous baselines are marked as non-baseline.
    Returns the stored hash record.
    """
    _ensure_monitoring_tables()

    # Mark existing baselines as non-baseline
    database.db_pool.execute(
        "UPDATE config_hashes SET is_baseline = 0 WHERE target_id = ? AND is_baseline = 1",
        (target_id,),
    )

    hash_sha256 = compute_config_hash(config_snapshot)
    hash_id = str(uuid.uuid4())

    database.db_pool.execute(
        """INSERT INTO config_hashes
           (id, target_id, tenant_id, org_id, hash_sha256, config_snapshot, is_baseline)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (hash_id, target_id, tenant_id, org_id, hash_sha256,
         json.dumps(config_snapshot, default=str), 1),
    )

    # Audit
    audit_logger.log(
        action="baseline_stored",
        user_id="system",
        resource_type="config_hash",
        resource_id=hash_id,
        new_value={"target_id": target_id, "hash": hash_sha256},
        tenant_id=tenant_id,
    )

    return _get_hash_record(hash_id)


def get_baseline(target_id: str) -> Optional[dict]:
    """Get the current baseline hash for a target, or None."""
    _ensure_monitoring_tables()
    return database.db_pool.fetch_one(
        "SELECT * FROM config_hashes WHERE target_id = ? AND is_baseline = 1",
        (target_id,),
    )


def detect_changes(target_id: str, tenant_id: str, org_id: str,
                   current_config: Optional[dict] = None) -> dict:
    """Compare current target config to baseline and detect changes.

    If current_config is not provided, fetches from targets table.

    Returns a ChangeDetectionResult dict.
    """
    _ensure_monitoring_tables()

    # Get baseline
    baseline = get_baseline(target_id)
    if not baseline:
        return {
            "target_id": target_id,
            "tenant_id": tenant_id,
            "org_id": org_id,
            "has_changed": False,
            "current_hash": "",
            "baseline_hash": None,
            "changed_fields": [],
            "assessment_triggered": False,
            "assessment_id": None,
            "message": "No baseline found for target",
        }

    # Get current config
    if current_config is None:
        target = database.db_pool.fetch_one(
            "SELECT * FROM targets WHERE id = ?", (target_id,)
        )
        if not target:
            return {
                "target_id": target_id,
                "tenant_id": tenant_id,
                "org_id": org_id,
                "has_changed": False,
                "current_hash": "",
                "baseline_hash": baseline["hash_sha256"],
                "changed_fields": [],
                "assessment_triggered": False,
                "assessment_id": None,
                "message": "Target not found",
            }
        current_config = dict(target)

    current_hash = compute_config_hash(current_config)

    # Strip metadata fields that don't indicate meaningful config change
    baseline_snapshot = json.loads(baseline.get("config_snapshot", "{}"))
    meaningful_fields = ["name", "type", "provider", "endpoint_url",
                         "capabilities", "description", "tags", "classification"]

    changed_fields = []
    for field in meaningful_fields:
        old_val = baseline_snapshot.get(field, "")
        new_val = current_config.get(field, "")
        if str(old_val) != str(new_val):
            changed_fields.append(field)

    has_changed = len(changed_fields) > 0

    result = {
        "target_id": target_id,
        "tenant_id": tenant_id,
        "org_id": org_id,
        "has_changed": has_changed,
        "current_hash": current_hash,
        "baseline_hash": baseline["hash_sha256"],
        "changed_fields": changed_fields,
        "assessment_triggered": False,
        "assessment_id": None,
        "message": f"Change detected in fields: {', '.join(changed_fields)}" if has_changed else "No changes detected",
    }

    if has_changed:
        # Update baseline to current state
        store_baseline(target_id, tenant_id, org_id, current_config)

        # Trigger auto-reassessment
        assessment = create_assessment(
            target_id, tenant_id, org_id,
            reason=f"auto_reassessment_due_to_change:{','.join(changed_fields)}"
        )
        result["assessment_triggered"] = True
        result["assessment_id"] = assessment["id"]

        audit_logger.log(
            action="change_detected",
            user_id="system",
            resource_type="target",
            resource_id=target_id,
            new_value={
                "changed_fields": changed_fields,
                "assessment_id": assessment["id"],
            },
            tenant_id=tenant_id,
        )

    return result


def create_assessment(target_id: str, tenant_id: str, org_id: str,
                      assessment_type: str = "security-decision-tree",
                      reason: str = "manual_trigger") -> dict:
    """Create an assessment record (simulates SDT integration).

    Generates realistic-looking findings based on target config.
    """
    _ensure_monitoring_tables()

    assessment_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    # Generate simulated findings
    import random
    target = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )

    name = target.get("name", "unknown") if target else "unknown"
    target_type = target.get("type", "api_endpoint") if target else "api_endpoint"

    # Deterministic-ish score based on target name hash
    name_hash = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
    score = 50 + (name_hash % 51)  # 50-100

    if score >= 85:
        level = "LOW"
    elif score >= 70:
        level = "MEDIUM"
    else:
        level = "HIGH"

    findings = []
    finding_templates = [
        {"title": "Weak authentication mechanism detected", "severity": "HIGH", "cve": "CVE-2024-1234"},
        {"title": "Missing TLS on internal endpoint", "severity": "MEDIUM", "cve": ""},
        {"title": "Verbose error messages may leak information", "severity": "LOW", "cve": ""},
        {"title": "Outdated dependency with known vulnerability", "severity": "CRITICAL", "cve": "CVE-2025-5678"},
        {"title": "Insufficient rate limiting on API", "severity": "MEDIUM", "cve": ""},
        {"title": "Unencrypted configuration data", "severity": "HIGH", "cve": "CVE-2024-9999"},
        {"title": "Missing audit logging on sensitive operations", "severity": "MEDIUM", "cve": ""},
        {"title": "Default credentials detected in config", "severity": "CRITICAL", "cve": "CVE-2025-1111"},
    ]

    num_findings = min(5, max(1, (100 - score) // 10))
    selected = random.sample(finding_templates, num_findings)
    for i, tmpl in enumerate(selected):
        findings.append({
            "id": f"F-{name_hash % 10000:04d}-{i+1}",
            "title": tmpl["title"],
            "severity": tmpl["severity"],
            "cve_id": tmpl["cve"],
            "status": "open",
        })

    recommendations = [
        "Enforce MFA for all admin accounts",
        "Enable TLS 1.3 on all internal services",
        "Review and update dependency versions monthly",
        "Implement comprehensive audit logging",
    ]

    findings_json = json.dumps(findings)
    recs_json = json.dumps(recommendations)

    database.db_pool.execute(
        """INSERT INTO assessments
           (id, target_id, tenant_id, org_id, assessment_type, status, score, level,
            findings, recommendations, reason, created_at, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (assessment_id, target_id, tenant_id, org_id, assessment_type,
         "COMPLETED", score, level, findings_json, recs_json, reason, now, now),
    )

    # Update posture score
    _update_posture(org_id, target_id)

    # Fire webhooks
    fire_webhooks(tenant_id, org_id, "assessment.completed", {
        "assessment_id": assessment_id,
        "target_id": target_id,
        "score": score,
        "level": level,
        "findings_count": len(findings),
    })

    # Check for critical findings and fire notification
    critical_findings = [f for f in findings if f["severity"] == "CRITICAL"]
    if critical_findings:
        fire_webhooks(tenant_id, org_id, "finding.critical", {
            "assessment_id": assessment_id,
            "target_id": target_id,
            "critical_findings": critical_findings,
        })

    # Audit
    audit_logger.log(
        action="assessment_created",
        user_id="system",
        resource_type="assessment",
        resource_id=assessment_id,
        new_value={"target_id": target_id, "score": score, "level": level},
        tenant_id=tenant_id,
    )

    return {
        "id": assessment_id,
        "target_id": target_id,
        "tenant_id": tenant_id,
        "org_id": org_id,
        "status": "COMPLETED",
        "score": score,
        "level": level,
        "findings": findings,
        "recommendations": recommendations,
        "created_at": now,
        "completed_at": now,
    }


def _update_posture(org_id: str, target_id: Optional[str] = None):
    """Update posture score for an org based on its assessments."""
    _ensure_monitoring_tables()

    # Aggregate assessment data
    assessments = database.db_pool.fetch_all(
        "SELECT * FROM assessments WHERE org_id = ? ORDER BY created_at DESC",
        (org_id,),
    )

    if not assessments:
        return

    # Get all findings
    all_findings = []
    for a in assessments:
        try:
            all_findings.extend(json.loads(a.get("findings", "[]")))
        except (TypeError, json.JSONDecodeError):
            pass

    # Count by severity
    critical = sum(1 for f in all_findings if f.get("severity") == "CRITICAL")
    high = sum(1 for f in all_findings if f.get("severity") == "HIGH")
    medium = sum(1 for f in all_findings if f.get("severity") == "MEDIUM")
    low = sum(1 for f in all_findings if f.get("severity") == "LOW")

    # Calculate overall score (weighted)
    scores = [a.get("score", 0) for a in assessments]
    overall = int(sum(scores) / len(scores)) if scores else 0

    if overall >= 85:
        level = "LOW_RISK"
    elif overall >= 70:
        level = "MEDIUM_RISK"
    else:
        level = "HIGH_RISK"

    # Determine trend
    if len(scores) >= 2:
        trend = "improving" if scores[-1] > scores[-2] else ("declining" if scores[-1] < scores[-2] else "stable")
    else:
        trend = "stable"

    last_assessment = assessments[0]["created_at"] if assessments else None

    # Upsert posture score
    existing = database.db_pool.fetch_one(
        "SELECT id FROM posture_scores WHERE org_id = ? AND (target_id = ? OR target_id IS NULL)",
        (org_id, target_id),
    )

    if existing:
        database.db_pool.execute(
            """UPDATE posture_scores SET overall_score=?, level=?, assessment_count=?,
               finding_count=?, critical_count=?, high_count=?, medium_count=?,
               low_count=?, last_assessment_at=?, trend=?, updated_at=datetime('now')
               WHERE id=?""",
            (overall, level, len(assessments), len(all_findings),
             critical, high, medium, low, last_assessment, trend, existing["id"]),
        )
    else:
        posture_id = str(uuid.uuid4())
        database.db_pool.execute(
            """INSERT INTO posture_scores
               (id, org_id, target_id, overall_score, level, assessment_count,
                finding_count, critical_count, high_count, medium_count, low_count,
                last_assessment_at, trend)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (posture_id, org_id, target_id, overall, level, len(assessments),
             len(all_findings), critical, high, medium, low, last_assessment, trend),
        )


def get_posture(org_id: str, target_id: Optional[str] = None) -> Optional[dict]:
    """Get posture score for an org (and optionally target)."""
    _ensure_monitoring_tables()
    if target_id:
        return database.db_pool.fetch_one(
            "SELECT * FROM posture_scores WHERE org_id = ? AND target_id = ?",
            (org_id, target_id),
        )
    # Return the most recent posture record for this org (any target)
    return database.db_pool.fetch_one(
        "SELECT * FROM posture_scores WHERE org_id = ? ORDER BY updated_at DESC",
        (org_id,),
    )


def get_assessments(target_id: Optional[str] = None,
                    tenant_id: Optional[str] = None,
                    org_id: Optional[str] = None,
                    limit: int = 50) -> list[dict]:
    """Query assessments with optional filters."""
    _ensure_monitoring_tables()
    conditions = []
    params = []

    if target_id:
        conditions.append("target_id = ?")
        params.append(target_id)
    if tenant_id:
        conditions.append("tenant_id = ?")
        params.append(tenant_id)
    if org_id:
        conditions.append("org_id = ?")
        params.append(org_id)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(limit)

    rows = database.db_pool.fetch_all(
        f"SELECT * FROM assessments {where} ORDER BY created_at DESC LIMIT ?",
        tuple(params),
    )

    # Deserialize JSON fields
    for row in rows:
        for field in ("findings", "recommendations"):
            try:
                row[field] = json.loads(row[field])
            except (TypeError, json.JSONDecodeError):
                pass

    return rows


def _get_hash_record(hash_id: str) -> Optional[dict]:
    return database.db_pool.fetch_one(
        "SELECT * FROM config_hashes WHERE id = ?", (hash_id,)
    )


# ── Webhook Notification Stub ──────────────────────────────────────

def fire_webhooks(tenant_id: str, org_id: str, event_type: str, payload: dict):
    """Fire webhook notifications for matching configurations.

    This is a stub — in production it would make HTTP calls.
    Logs delivery to webhook_deliveries table.
    """
    _ensure_monitoring_tables()

    webhooks = database.db_pool.fetch_all(
        """SELECT * FROM webhook_configs
           WHERE tenant_id = ? AND is_active = 1""",
        (tenant_id,),
    )

    for wh in webhooks:
        events = json.loads(wh.get("events", "[]"))
        if event_type not in events and f"{event_type.split('.')[0]}.*" not in events:
            continue

        delivery_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Simulate webhook delivery (stub)
        # In production, this would make httpx.post(wh["url"], json=payload)
        import httpx
        response_status = None
        error_message = None
        delivery_status = "pending"

        try:
            # Attempt actual delivery if URL is reachable
            client = httpx.Client(timeout=5.0)
            resp = client.post(wh["url"], json={
                "event": event_type,
                "payload": payload,
                "timestamp": now,
            })
            response_status = resp.status_code
            delivery_status = "success" if 200 <= resp.status_code < 300 else "failed"
            if delivery_status == "failed":
                error_message = resp.text[:500]
        except Exception as e:
            delivery_status = "failed"
            error_message = str(e)[:500]

        # Record delivery
        database.db_pool.execute(
            """INSERT INTO webhook_deliveries
               (id, webhook_id, event_type, payload, response_status, status, error_message, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (delivery_id, wh["id"], event_type, json.dumps(payload),
             response_status, delivery_status, error_message, now),
        )

        # Update last triggered
        database.db_pool.execute(
            "UPDATE webhook_configs SET last_triggered_at = ? WHERE id = ?",
            (now, wh["id"]),
        )

    # Also log as audit event
    audit_logger.log(
        action="webhook_fired",
        user_id="system",
        resource_type="webhook",
        new_value={"event_type": event_type, "payload_keys": list(payload.keys())},
        tenant_id=tenant_id,
    )


def get_webhook_deliveries(webhook_id: Optional[str] = None, limit: int = 50) -> list[dict]:
    """Query webhook delivery history."""
    _ensure_monitoring_tables()
    if webhook_id:
        return database.db_pool.fetch_all(
            "SELECT * FROM webhook_deliveries WHERE webhook_id = ? ORDER BY created_at DESC LIMIT ?",
            (webhook_id, limit),
        )
    return database.db_pool.fetch_all(
        "SELECT * FROM webhook_deliveries ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )
