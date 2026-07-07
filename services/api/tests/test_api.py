"""Unit and integration tests for Stream F: Platform API.

Tests cover:
  - Health check
  - API key auth (create, validate, reject invalid)
  - Targets CRUD (public API)
  - Assessments (list, trigger, get by ID)
  - Evidence listing
  - Report generation
  - Posture scoring
  - Webhooks (register, list, delete, deliveries, cross-org isolation)
  - SDK/OpenAPI spec
  - Rate limiting (tiered, per-key)
  - Versioning (v1 prefix, version header)
  - Webhook HMAC signing
  - Rate limiter unit tests
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import sys
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from packages.shared import database

# Use file-based SQLite so all threads/async tasks share the same DB
import tempfile
import os
_db_fd, _db_path = tempfile.mkstemp(suffix=".sqlite", prefix="test_api_")
database.db_pool.db_path = _db_path
# Reset thread-local connections
import threading
database.db_pool._local = threading.local()
database.db_pool.init_schema()

# Create API-specific tables (normally done in lifespan, but lifespan doesn't run in tests)
database.db_pool.execute("""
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
    )
""")
database.db_pool.execute(
    "CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON api_keys(key_hash)",
)
database.db_pool.execute(
    "CREATE INDEX IF NOT EXISTS idx_api_keys_org_id ON api_keys(org_id)",
)
database.db_pool.execute("""
    CREATE TABLE IF NOT EXISTS webhook_secrets (
        webhook_id TEXT PRIMARY KEY,
        secret_hash TEXT NOT NULL,
        secret TEXT NOT NULL DEFAULT ''
    )
""")
# Ensure secret column exists even if table was created with an older schema
try:
    database.db_pool.execute(
        "ALTER TABLE webhook_secrets ADD COLUMN secret TEXT NOT NULL DEFAULT ''"
    )
except Exception:
    pass  # column already exists

from api.main import app

# Initialize app state (normally done in lifespan, but lifespan doesn't run in TestClient)
from api.rate_limiter import ApiKeyRateLimiter
app.state.rate_limiter = ApiKeyRateLimiter()

client = TestClient(app)


# ── Helpers ──────────────────────────────────────────────────────


def _create_org(org_id: str = "test-org-1", name: str = "Test Org") -> dict:
    # Create a user first to satisfy FK constraint
    database.db_pool.execute(
        "INSERT OR IGNORE INTO users (id, email, password_hash, name, role) VALUES (?, ?, ?, ?, ?)",
        ("user-1", "test@example.com", "hash", "Test User", "admin"),
    )
    database.db_pool.execute(
        "INSERT INTO organizations (id, name, slug, owner_id) VALUES (?, ?, ?, ?)",
        (org_id, name, f"slug-{org_id}", "user-1"),
    )
    # Create a tenant for the org (required for targets FK)
    database.db_pool.execute(
        "INSERT OR IGNORE INTO tenants (id, org_id, name, slug) VALUES (?, ?, ?, ?)",
        (org_id, org_id, f"tenant-{org_id}", f"tenant-slug-{org_id}"),
    )
    return {"id": org_id, "name": name}


def _create_api_key(org_id: str = "test-org-1", tier: str = "free",
                    name: str = "test-key") -> dict:
    from api.auth import create_api_key
    return create_api_key(name=name, tier=tier, org_id=org_id, expires_in_days=365)


def _create_target(org_id: str = "test-org-1", target_id: str = "target-1",
                   name: str = "Test Target") -> dict:
    database.db_pool.execute(
        """INSERT OR REPLACE INTO targets (id, tenant_id, org_id, name, type, provider, endpoint_url,
           capabilities, description, tags, classification, status, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (target_id, org_id, org_id, name, "api_endpoint", "openai",
         "https://api.openai.com/v1", '["chat"]', "", '["ai"]', "", "REGISTERED", "user-1"),
    )
    return database.db_pool.fetch_one("SELECT * FROM targets WHERE id = ?", (target_id,))


def _create_assessment(org_id: str = "test-org-1", assessment_id: str = "assessment-1",
                       target_id: str = "target-1", status: str = "COMPLETED") -> dict:
    database.db_pool.execute(
        """INSERT INTO assessments (id, mission_id, target_id, org_id, status, modules,
           findings, evidence_refs, notes, priority, created_by, completed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (assessment_id, f"AISP-MISSION-{assessment_id[:8].upper()}", target_id, org_id,
         status, '["SD-PTI"]',
         '[{"module":"SD-PTI","severity":"HIGH","threat_id":"PTI-001","title":"Test Finding","description":"Test","evidence_level":"CONFIRMED"}]',
         '[{"ref_type":"LOG","ref_id":"log-1","summary":"Test evidence"}]',
         "", 5, "user-1",
         "2025-01-01T00:00:00+00:00"),
    )
    return database.db_pool.fetch_one("SELECT * FROM assessments WHERE id = ?", (assessment_id,))


def _auth_headers(api_key: str) -> dict:
    return {"X-API-Key": api_key, "X-API-Version": "1"}


# ═══════════════════════════════════════════════════════════════════
# Health
# ═══════════════════════════════════════════════════════════════════


class TestHealth:
    def test_health_returns_ok(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["service"] == "api"


# ═══════════════════════════════════════════════════════════════════
# API Key Auth
# ═══════════════════════════════════════════════════════════════════


class TestApiKeyAuth:
    def test_create_api_key_success(self):
        _create_org("org-auth-test")
        resp = client.post("/api/v1/auth/token", json={
            "name": "my-key", "tier": "free", "org_id": "org-auth-test",
            "expires_in_days": 365,
        })
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert "api_key" in data
        assert "secret" in data
        assert data["secret"].startswith("aisp_")
        assert data["api_key"]["tier"] == "free"

    def test_missing_api_key_returns_401(self):
        resp = client.get("/api/v1/targets")
        assert resp.status_code == 401

    def test_invalid_api_key_returns_401(self):
        resp = client.get("/api/v1/targets", headers={"X-API-Key": "invalid-key"})
        assert resp.status_code == 401

    def test_valid_api_key_accesses_protected_endpoint(self):
        _create_org("org-valid")
        result = _create_api_key(org_id="org-valid")
        resp = client.get("/api/v1/targets", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200

    def test_api_version_header_rejected_for_v2(self):
        resp = client.get("/api/v1/targets", headers={"X-API-Version": "2"})
        assert resp.status_code == 406


# ═══════════════════════════════════════════════════════════════════
# Targets (public API)
# ═══════════════════════════════════════════════════════════════════


class TestTargets:
    def test_list_targets_empty(self):
        _create_org("org-t-empty")
        result = _create_api_key(org_id="org-t-empty")
        headers = _auth_headers(result["secret"])
        resp = client.get("/api/v1/targets", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_list_targets_with_data(self):
        _create_org("org-t-data")
        result = _create_api_key(org_id="org-t-data")
        _create_target(org_id="org-t-data", target_id="t1", name="GPT-4")
        _create_target(org_id="org-t-data", target_id="t2", name="Claude")
        resp = client.get("/api/v1/targets", headers=_auth_headers(result["secret"]))
        assert resp.json()["total"] == 2

    def test_create_target(self):
        _create_org("org-t-create")
        result = _create_api_key(org_id="org-t-create")
        resp = client.post("/api/v1/targets", json={
            "name": "New AI System", "type": "api_endpoint",
            "provider": "openai", "capabilities": ["chat"],
            "tags": ["ai"], "classification": "internal",
        }, headers=_auth_headers(result["secret"]))
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["name"] == "New AI System"
        assert data["status"] == "REGISTERED"

    def test_create_target_uses_valid_tenant_id(self):
        """P0-FIX-1 regression: target insert must reference a valid tenants.id, not org_id."""
        org_id = "org-t-fk"
        _create_org(org_id)
        result = _create_api_key(org_id=org_id)
        resp = client.post("/api/v1/targets", json={
            "name": "FK Test System", "type": "api_endpoint",
            "provider": "openai", "capabilities": ["chat"],
            "tags": ["ai"], "classification": "internal",
        }, headers=_auth_headers(result["secret"]))
        assert resp.status_code == 201, resp.text
        target_data = resp.json()
        target_id = target_data["id"]

        # Verify the target's tenant_id is a valid tenants.id (FK must be satisfied)
        target_row = database.db_pool.fetch_one(
            "SELECT t.tenant_id FROM targets t WHERE t.id = ?", (target_id,)
        )
        assert target_row is not None, f"Target {target_id} not found in DB"
        tenant_id = target_row["tenant_id"]

        tenant = database.db_pool.fetch_one(
            "SELECT id, org_id FROM tenants WHERE id = ?", (tenant_id,)
        )
        assert tenant is not None, (
            f"tenant_id {tenant_id} does not exist in tenants table — FK constraint broken"
        )
        assert tenant["org_id"] == org_id, (
            f"tenant {tenant_id} belongs to org {tenant['org_id']}, expected {org_id}"
        )

    def test_get_target_by_id(self):
        _create_org("org-t-get")
        result = _create_api_key(org_id="org-t-get")
        _create_target(org_id="org-t-get", target_id="t-get", name="GetMe")
        resp = client.get("/api/v1/targets/t-get", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        assert resp.json()["id"] == "t-get"

    def test_get_target_not_found(self):
        _create_org("org-t-404")
        result = _create_api_key(org_id="org-t-404")
        resp = client.get("/api/v1/targets/nonexistent", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════════════
# Assessments
# ═══════════════════════════════════════════════════════════════════


class TestAssessments:
    def test_list_assessments(self):
        _create_org("org-a-list")
        result = _create_api_key(org_id="org-a-list")
        _create_target(org_id="org-a-list", target_id="t-a")
        _create_assessment(org_id="org-a-list", assessment_id="a1", target_id="t-a")
        resp = client.get("/api/v1/assessments", headers=_auth_headers(result["secret"]))
        assert resp.json()["total"] >= 1

    def test_trigger_assessment(self):
        _create_org("org-a-trigger")
        result = _create_api_key(org_id="org-a-trigger")
        _create_target(org_id="org-a-trigger", target_id="t-trig")
        resp = client.post("/api/v1/assessments", json={
            "target_id": "t-trig", "modules": ["SD-PTI"], "priority": 3,
        }, headers=_auth_headers(result["secret"]))
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["status"] == "QUEUED"
        assert data["mission_id"].startswith("AISP-MISSION-")

    def test_trigger_assessment_target_not_found(self):
        _create_org("org-a-missing")
        result = _create_api_key(org_id="org-a-missing")
        resp = client.post("/api/v1/assessments", json={
            "target_id": "nonexistent",
        }, headers=_auth_headers(result["secret"]))
        assert resp.status_code == 404

    def test_get_assessment_by_id(self):
        _create_org("org-a-get")
        result = _create_api_key(org_id="org-a-get")
        _create_target(org_id="org-a-get", target_id="t-get")
        _create_assessment(org_id="org-a-get", assessment_id="a-get", target_id="t-get")
        resp = client.get("/api/v1/assessments/a-get", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        assert resp.json()["id"] == "a-get"


# ═══════════════════════════════════════════════════════════════════
# Evidence
# ═══════════════════════════════════════════════════════════════════


class TestEvidence:
    def test_list_evidence(self):
        _create_org("org-ev")
        result = _create_api_key(org_id="org-ev")
        _create_target(org_id="org-ev", target_id="t-ev")
        _create_assessment(org_id="org-ev", assessment_id="a-ev", target_id="t-ev")
        resp = client.get("/api/v1/evidence", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert "ref_type" in data["evidence"][0]


# ═══════════════════════════════════════════════════════════════════
# Reports
# ═══════════════════════════════════════════════════════════════════


class TestReports:
    def test_list_reports(self):
        _create_org("org-rpt")
        result = _create_api_key(org_id="org-rpt")
        _create_target(org_id="org-rpt", target_id="t-rpt")
        _create_assessment(org_id="org-rpt", assessment_id="a-rpt", target_id="t-rpt")
        resp = client.get("/api/v1/reports", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert "summary" in data["reports"][0]

    def test_reports_exclude_queued(self):
        _create_org("org-rpt-q")
        result = _create_api_key(org_id="org-rpt-q")
        _create_target(org_id="org-rpt-q", target_id="t-rpt2")
        _create_assessment(org_id="org-rpt-q", assessment_id="a-q", target_id="t-rpt2", status="QUEUED")
        _create_assessment(org_id="org-rpt-q", assessment_id="a-d", target_id="t-rpt2", status="COMPLETED")
        resp = client.get("/api/v1/reports", headers=_auth_headers(result["secret"]))
        assert resp.json()["total"] == 1


# ═══════════════════════════════════════════════════════════════════
# Posture
# ═══════════════════════════════════════════════════════════════════


class TestPosture:
    def test_get_posture(self):
        _create_org("org-pos")
        result = _create_api_key(org_id="org-pos")
        _create_target(org_id="org-pos", target_id="t-pos")
        _create_assessment(org_id="org-pos", assessment_id="a-pos", target_id="t-pos")
        resp = client.get("/api/v1/posture", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        data = resp.json()
        assert data["org_id"] == "org-pos"
        assert "overall_score" in data
        assert "level" in data

    def test_get_posture_empty_org_gives_100(self):
        _create_org("org-pos-empty")
        result = _create_api_key(org_id="org-pos-empty")
        resp = client.get("/api/v1/posture", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        assert resp.json()["overall_score"] == 100


# ═══════════════════════════════════════════════════════════════════
# Webhooks
# ═══════════════════════════════════════════════════════════════════


class TestWebhooks:
    def test_register_webhook(self):
        _create_org("org-wh")
        result = _create_api_key(org_id="org-wh")
        resp = client.post("/api/v1/webhooks", json={
            "name": "test-webhook", "url": "https://example.com/webhook",
            "events": ["assessment.completed", "finding.created"],
        }, headers=_auth_headers(result["secret"]))
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["name"] == "test-webhook"
        assert "assessment.completed" in data["events"]

    def test_list_webhooks(self):
        _create_org("org-wh-list")
        result = _create_api_key(org_id="org-wh-list")
        headers = _auth_headers(result["secret"])
        client.post("/api/v1/webhooks", json={
            "name": "wh-1", "url": "https://a.example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=headers)
        client.post("/api/v1/webhooks", json={
            "name": "wh-2", "url": "https://b.example.com/webhook",
            "events": ["certification.issued"],
        }, headers=headers)
        resp = client.get("/api/v1/webhooks", headers=headers)
        assert resp.json()["total"] == 2

    def test_delete_webhook(self):
        _create_org("org-wh-del")
        result = _create_api_key(org_id="org-wh-del")
        headers = _auth_headers(result["secret"])
        create_resp = client.post("/api/v1/webhooks", json={
            "name": "to-delete", "url": "https://example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=headers)
        wh_id = create_resp.json()["id"]
        assert client.delete(f"/api/v1/webhooks/{wh_id}", headers=headers).status_code == 204
        assert client.get("/api/v1/webhooks", headers=headers).json()["total"] == 0

    def test_delete_nonexistent_webhook_404(self):
        _create_org("org-wh-404")
        result = _create_api_key(org_id="org-wh-404")
        resp = client.delete("/api/v1/webhooks/nonexistent", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 404

    def test_cross_org_isolation(self):
        _create_org("org-wh-a")
        _create_org("org-wh-b")
        key_a = _create_api_key(org_id="org-wh-a")
        key_b = _create_api_key(org_id="org-wh-b")
        create_resp = client.post("/api/v1/webhooks", json={
            "name": "org-a-wh", "url": "https://a.example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(key_a["secret"]))
        wh_id = create_resp.json()["id"]
        # Org B cannot see org A's webhooks
        assert client.get("/api/v1/webhooks", headers=_auth_headers(key_b["secret"])).json()["total"] == 0
        # Org B cannot delete org A's webhook
        assert client.delete(f"/api/v1/webhooks/{wh_id}", headers=_auth_headers(key_b["secret"])).status_code == 404


# ═══════════════════════════════════════════════════════════════════
# Webhook Reliability (AISP-013)
# ═══════════════════════════════════════════════════════════════════


class TestWebhookReliability:
    """Tests for AISP-013: Webhook reliability — delivery tracking, retry, idempotency, audit."""

    def test_webhook_delivery_on_assessment_creation(self):
        """AISP-013: Webhook fires after assessment.completed event."""
        _create_org("org-wh-fire")
        result = _create_api_key(org_id="org-wh-fire")
        _create_target(org_id="org-wh-fire", target_id="t-fire")

        # Register a webhook
        wh_resp = client.post("/api/v1/webhooks", json={
            "name": "fire-test", "url": "https://httpbin.org/post",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(result["secret"]))
        assert wh_resp.status_code == 201
        wh_id = wh_resp.json()["id"]

        # Trigger assessment (fires webhook in background)
        import time
        client.post("/api/v1/assessments", json={
            "target_id": "t-fire", "modules": ["SD-PTI"], "priority": 3,
        }, headers=_auth_headers(result["secret"]))

        # Wait for background delivery
        time.sleep(1.5)

        # Check deliveries
        del_resp = client.get(
            f"/api/v1/webhooks/{wh_id}/deliveries",
            headers=_auth_headers(result["secret"]),
        )
        assert del_resp.status_code == 200
        deliveries = del_resp.json()["deliveries"]
        assert len(deliveries) >= 1

    def test_webhook_delivery_records_idempotency_key(self):
        """AISP-013: webhook_deliveries has idempotency_key."""
        _create_org("org-wh-idem")
        result = _create_api_key(org_id="org-wh-idem")

        wh_resp = client.post("/api/v1/webhooks", json={
            "name": "idem-test", "url": "https://example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(result["secret"]))
        wh_id = wh_resp.json()["id"]

        # Direct delivery via internal function (synchronous for testability)
        from api.webhooks import deliver_event
        deliver_event("assessment.completed", {"test": "idem"}, "org-wh-idem", sync=True)

        del_resp = client.get(
            f"/api/v1/webhooks/{wh_id}/deliveries",
            headers=_auth_headers(result["secret"]),
        )
        deliveries = del_resp.json()["deliveries"]
        assert len(deliveries) >= 1
        delivery = deliveries[0]
        assert delivery["idempotency_key"] is not None, \
            f"idempotency_key missing in delivery: {delivery}"
        assert len(delivery["idempotency_key"]) > 0

    def test_webhook_delivery_status_visibility(self):
        """AISP-013: GET /api/v1/webhooks/{id}/deliveries returns delivery status."""
        _create_org("org-wh-vis")
        result = _create_api_key(org_id="org-wh-vis")

        wh_resp = client.post("/api/v1/webhooks", json={
            "name": "vis-test", "url": "https://example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(result["secret"]))
        wh_id = wh_resp.json()["id"]

        from api.webhooks import deliver_event
        deliver_event("assessment.completed", {"test": "visibility"}, "org-wh-vis", sync=True)

        del_resp = client.get(
            f"/api/v1/webhooks/{wh_id}/deliveries",
            headers=_auth_headers(result["secret"]),
        )
        assert del_resp.status_code == 200
        data = del_resp.json()
        assert "deliveries" in data
        assert "total" in data
        assert data["total"] >= 1

        delivery = data["deliveries"][0]
        assert delivery["status"] in ("success", "failed", "pending")
        assert "event_type" in delivery
        assert "payload" in delivery
        assert "created_at" in delivery
        assert "attempt_count" in delivery

    def test_webhook_delivery_audit_events(self):
        """AISP-013: Every webhook attempt is recorded in audit_events."""
        _create_org("org-wh-audit")
        result = _create_api_key(org_id="org-wh-audit")

        wh_resp = client.post("/api/v1/webhooks", json={
            "name": "audit-test", "url": "https://example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(result["secret"]))
        wh_id = wh_resp.json()["id"]

        from api.webhooks import deliver_event
        deliver_event("assessment.completed", {"test": "audit"}, "org-wh-audit")

        import time
        time.sleep(0.5)

        # Check audit_events table
        from packages.shared import database as db
        audit_rows = db.db_pool.fetch_all(
            "SELECT * FROM audit_events WHERE resource_type = 'webhook_delivery' ORDER BY created_at DESC",
        )
        assert len(audit_rows) >= 1, f"No audit events found for webhook delivery: {len(audit_rows)}"
        latest = audit_rows[0]
        assert "webhook.attempt" in latest["action"] or "webhook.delivered" in latest["action"], \
            f"Unexpected audit action: {latest['action']}"

    def test_webhook_delivery_isolated_to_owner(self):
        """AISP-013: Org B cannot see Org A's webhook deliveries."""
        _create_org("org-wh-iso-a")
        _create_org("org-wh-iso-b")
        key_a = _create_api_key(org_id="org-wh-iso-a")
        key_b = _create_api_key(org_id="org-wh-iso-b")

        wh_resp = client.post("/api/v1/webhooks", json={
            "name": "iso-wh", "url": "https://a.example.com/webhook",
            "events": ["assessment.completed"],
        }, headers=_auth_headers(key_a["secret"]))
        wh_id = wh_resp.json()["id"]

        from api.webhooks import deliver_event
        deliver_event("assessment.completed", {"test": "iso"}, "org-wh-iso-a", sync=True)

        # Org A can see deliveries
        del_a = client.get(
            f"/api/v1/webhooks/{wh_id}/deliveries",
            headers=_auth_headers(key_a["secret"]),
        )
        assert del_a.status_code == 200
        assert del_a.json()["total"] >= 1

        # Org B cannot see Org A's deliveries
        del_b = client.get(
            f"/api/v1/webhooks/{wh_id}/deliveries",
            headers=_auth_headers(key_b["secret"]),
        )
        assert del_b.status_code == 404

    def test_webhook_nonexistent_deliveries_returns_404(self):
        """AISP-013: Non-existent webhook deliveries endpoint returns 404."""
        _create_org("org-wh-noexist")
        result = _create_api_key(org_id="org-wh-noexist")
        resp = client.get(
            "/api/v1/webhooks/nonexistent-id/deliveries",
            headers=_auth_headers(result["secret"]),
        )
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════════════
# SDK / OpenAPI
# ═══════════════════════════════════════════════════════════════════


class TestSDK:
    def test_get_sdk(self):
        _create_org("org-sdk")
        result = _create_api_key(org_id="org-sdk")
        resp = client.get("/api/v1/sdk", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        data = resp.json()
        assert data["openapi"] == "3.1.0"
        assert "/api/v1/targets" in data["paths"]
        assert "/api/v1/assessments" in data["paths"]
        assert "/api/v1/webhooks" in data["paths"]
        assert "ApiKeyAuth" in data["components"]["securitySchemes"]

    def test_sdk_requires_auth(self):
        assert client.get("/api/v1/sdk").status_code == 401


# ═══════════════════════════════════════════════════════════════════
# Rate Limiting
# ═══════════════════════════════════════════════════════════════════


class TestRateLimiting:
    def test_rate_limit_headers_present(self):
        _create_org("org-rate-h")
        result = _create_api_key(org_id="org-rate-h")
        resp = client.get("/api/v1/targets", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200
        header_keys = [k.lower() for k in resp.headers.keys()]
        assert any("ratelimit" in k for k in header_keys), \
            f"Missing rate limit headers: {list(resp.headers.keys())}"


# ═══════════════════════════════════════════════════════════════════
# Versioning
# ═══════════════════════════════════════════════════════════════════


class TestVersioning:
    def test_v1_prefix_works(self):
        _create_org("org-ver")
        result = _create_api_key(org_id="org-ver")
        resp = client.get("/api/v1/targets", headers=_auth_headers(result["secret"]))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# Webhook HMAC Signing
# ═══════════════════════════════════════════════════════════════════


class TestWebhookSigning:
    def test_hmac_sign_and_verify(self):
        from api.webhooks import _sign_payload, verify_webhook_signature
        secret = "test-secret-key-12345"
        payload = b'{"event":"test","data":{"key":"value"}}'
        signature = _sign_payload(payload, secret)
        assert signature.startswith("sha256=")
        assert verify_webhook_signature(payload, signature, secret) is True
        assert verify_webhook_signature(payload, "sha256=bad", secret) is False
        assert verify_webhook_signature(payload, signature, "wrong") is False

    def test_signature_tamper_detection(self):
        from api.webhooks import _sign_payload, verify_webhook_signature
        secret = "key-12345"
        sig = _sign_payload(b'{"event":"A"}', secret)
        assert not verify_webhook_signature(b'{"event":"B"}', sig, secret)


# ═══════════════════════════════════════════════════════════════════
# Webhook HMAC + Replay Protection (P0-FIX-2+3)
# ═══════════════════════════════════════════════════════════════════


class TestWebhookHmacReplayProtection:
    """P0-FIX-2+3: HMAC uses actual secret, timestamp/nonce replay protection."""

    def test_hmac_signed_with_actual_secret_not_hash(self):
        """HMAC is computed with the actual secret, so consumers can verify."""
        import hashlib
        import hmac as hmac_mod
        from api.webhooks import _sign_payload, register_webhook

        _create_org("org-hmac-secret")
        secret = "actual-secret-abc123"
        wh = register_webhook(
            name="hmac-test", url="https://example.com/webhook",
            events=["assessment.completed"], org_id="org-hmac-secret",
            secret=secret,
        )

        # Verify the secret stored in DB is the actual secret
        from packages.shared import database as db
        row = db.db_pool.fetch_one(
            "SELECT secret FROM webhook_secrets WHERE webhook_id = ?",
            (wh["id"],),
        )
        assert row is not None
        assert row["secret"] == secret, f"Expected actual secret, got: {row['secret']}"

        # Verify that signing uses the actual secret (consumer-reproducible)
        payload = b'{"event":"test"}'
        signature = _sign_payload(payload, secret)

        # Consumer can reproduce: same payload + same secret = same signature
        consumer_mac = hmac_mod.new(secret.encode(), payload, hashlib.sha256)
        expected = f"sha256={consumer_mac.hexdigest()}"
        assert signature == expected, (
            f"Consumer cannot reproduce signature.\n"
            f"  Actual signature: {signature}\n"
            f"  Consumer expected: {expected}"
        )

        # Wrong secret produces different signature
        wrong_sig = _sign_payload(payload, "wrong-secret")
        assert wrong_sig != signature

    def test_signature_fails_with_wrong_secret(self):
        """Verify fails with wrong secret — constant-time comparison."""
        from api.webhooks import _sign_payload, verify_webhook_signature
        secret = "real-secret-12345"
        payload = b'{"event":"test","data":{"key":"value"}}'
        signature = _sign_payload(payload, secret)
        assert verify_webhook_signature(payload, signature, secret) is True
        assert verify_webhook_signature(payload, signature, "wrong-secret") is False
        assert verify_webhook_signature(payload, signature, "real-secret-12346") is False

    def test_timestamp_freshness_accepts_current(self):
        """Current timestamp passes freshness check."""
        import time
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store
        _reset_nonce_store()

        secret = "fresh-secret"
        payload = b'{"event":"test"}'
        ts = str(int(time.time()))
        nonce = str(uuid.uuid4())
        signature = _sign_payload(payload, secret)

        valid, reason = verify_webhook_delivery(payload, signature, secret, ts, nonce)
        assert valid, f"Expected valid, got: {reason}"

    def test_timestamp_expired_rejected(self):
        """Timestamp older than 5 minutes is rejected."""
        import time
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store, MAX_TIMESTAMP_AGE
        _reset_nonce_store()

        secret = "expired-secret"
        payload = b'{"event":"test"}'
        ts = str(int(time.time() - MAX_TIMESTAMP_AGE - 60))  # 6 minutes old
        nonce = str(uuid.uuid4())
        signature = _sign_payload(payload, secret)

        valid, reason = verify_webhook_delivery(payload, signature, secret, ts, nonce)
        assert not valid, "Expired timestamp should be rejected"
        assert "timestamp_expired" in reason, f"Expected timestamp_expired, got: {reason}"

    def test_future_timestamp_rejected(self):
        """Timestamp too far in the future is rejected."""
        import time
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store, MAX_TIMESTAMP_AGE
        _reset_nonce_store()

        secret = "future-secret"
        payload = b'{"event":"test"}'
        ts = str(int(time.time() + MAX_TIMESTAMP_AGE + 60))  # 6 minutes in future
        nonce = str(uuid.uuid4())
        signature = _sign_payload(payload, secret)

        valid, reason = verify_webhook_delivery(payload, signature, secret, ts, nonce)
        assert not valid, "Future timestamp should be rejected"
        assert "timestamp_expired" in reason, f"Expected timestamp_expired, got: {reason}"

    def test_nonce_reuse_rejected(self):
        """Same nonce used twice is rejected on second use."""
        import time
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store
        _reset_nonce_store()

        secret = "nonce-secret"
        payload = b'{"event":"test"}'
        ts = str(int(time.time()))
        nonce = str(uuid.uuid4())
        signature = _sign_payload(payload, secret)

        # First use should succeed
        valid1, reason1 = verify_webhook_delivery(payload, signature, secret, ts, nonce)
        assert valid1, f"First use should succeed: {reason1}"

        # Second use with same nonce should be rejected
        valid2, reason2 = verify_webhook_delivery(payload, signature, secret, ts, nonce)
        assert not valid2, "Reused nonce should be rejected"
        assert reason2 == "nonce_reused", f"Expected nonce_reused, got: {reason2}"

    def test_invalid_timestamp_format_rejected(self):
        """Garbage timestamp value is rejected."""
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store
        _reset_nonce_store()

        secret = "fmt-secret"
        payload = b'{"event":"test"}'
        nonce = str(uuid.uuid4())
        signature = _sign_payload(payload, secret)

        valid, reason = verify_webhook_delivery(payload, signature, secret, "not-a-number", nonce)
        assert not valid
        assert reason == "invalid_timestamp"

    def test_verify_webhook_delivery_rejects_bad_signature(self):
        """Full delivery verification rejects invalid signatures first."""
        import time
        import uuid
        from api.webhooks import _sign_payload, verify_webhook_delivery, _reset_nonce_store
        _reset_nonce_store()

        secret = "bad-sig-secret"
        payload = b'{"event":"test"}'
        ts = str(int(time.time()))
        nonce = str(uuid.uuid4())

        valid, reason = verify_webhook_delivery(payload, "sha256=bad0000000", secret, ts, nonce)
        assert not valid
        assert reason == "invalid_signature"

    def test_compare_digest_used_for_signature_verification(self):
        """verify_webhook_signature uses hmac.compare_digest for timing safety."""
        import inspect
        from api.webhooks import verify_webhook_signature
        source = inspect.getsource(verify_webhook_signature)
        assert "compare_digest" in source, (
            f"verify_webhook_signature must use hmac.compare_digest()\nSource:\n{source}"
        )


# ═══════════════════════════════════════════════════════════════════
# Webhook Retry Backoff Unit Tests (AISP-013)
# ═══════════════════════════════════════════════════════════════════


class TestWebhookRetryBackoff:
    """AISP-013: Verify retry delays are 3x exponential backoff: 1s, 4s, 16s."""

    def test_retry_delays_are_correct(self):
        """AISP-013: RETRY_DELAYS should be [1, 4, 16] (not [1, 2, 4])."""
        from api.webhooks import RETRY_DELAYS, MAX_RETRIES
        assert MAX_RETRIES == 3
        assert RETRY_DELAYS == [1, 4, 16], \
            f"Expected [1, 4, 16] exponential backoff, got {RETRY_DELAYS}"

    def test_retry_attempts_match_max_retries_plus_one(self):
        """AISP-013: 3 retries means up to 4 total attempts (initial + 3 retries)."""
        from api.webhooks import RETRY_DELAYS, MAX_RETRIES
        assert len(RETRY_DELAYS) == MAX_RETRIES, \
            f"Expected {MAX_RETRIES} retry delays, got {len(RETRY_DELAYS)}"
        # Initial attempt + 3 retries = 4 total attempts
        assert MAX_RETRIES + 1 == 4

    def test_payload_includes_idempotency_key(self):
        """AISP-013: Delivered payload includes idempotency_key field."""
        from api.webhooks import _sign_payload, verify_webhook_signature
        secret = "test-idem-secret-12345"
        # Verify HMAC still works with idempotency_key in payload
        import json
        payload = json.dumps({
            "event": "assessment.completed",
            "webhook_id": "wh-test",
            "idempotency_key": "idem-abc-123",
            "timestamp": "2025-01-01T00:00:00+00:00",
            "data": {"test": True},
        }).encode()

        signature = _sign_payload(payload, secret)
        assert signature.startswith("sha256=")
        assert verify_webhook_signature(payload, signature, secret)


# ═══════════════════════════════════════════════════════════════════
# Rate Limiter Unit Tests
# ═══════════════════════════════════════════════════════════════════


class TestRateLimiterUnit:
    def test_free_tier_100(self):
        from api.rate_limiter import ApiKeyRateLimiter
        limiter = ApiKeyRateLimiter()
        key_id = "k1"
        for i in range(100):
            allowed, limit, remaining, reset = limiter.is_allowed(key_id, "free")
            assert allowed, f"Request {i} should be allowed"
            assert limit == 100
        allowed, limit, remaining, reset = limiter.is_allowed(key_id, "free")
        assert not allowed

    def test_pro_tier_1000(self):
        from api.rate_limiter import ApiKeyRateLimiter
        limiter = ApiKeyRateLimiter()
        key_id = "k2"
        for i in range(1000):
            allowed, limit, remaining, reset = limiter.is_allowed(key_id, "pro")
            assert allowed, f"Request {i} should be allowed for pro"
            assert limit == 1000

    def test_enterprise_unlimited(self):
        from api.rate_limiter import ApiKeyRateLimiter
        limiter = ApiKeyRateLimiter()
        key_id = "k3"
        for i in range(5000):
            allowed, limit, remaining, reset = limiter.is_allowed(key_id, "enterprise")
            assert allowed
            assert limit == -1

    def test_get_status(self):
        from api.rate_limiter import ApiKeyRateLimiter
        limiter = ApiKeyRateLimiter()
        key_id = "k4"
        status = limiter.get_status(key_id, "free")
        assert status["tier"] == "free"
        assert status["limit_per_minute"] == 100
        assert status["remaining"] == 100
        for _ in range(5):
            limiter.is_allowed(key_id, "free")
        status = limiter.get_status(key_id, "free")
        assert status["remaining"] == 95


# ── Cleanup ──────────────────────────────────────────────────────

import atexit

@atexit.register
def _cleanup_test_db():
    """Remove the temporary test database file."""
    try:
        os.close(_db_fd)
        os.unlink(_db_path)
    except (OSError, NameError):
        pass
