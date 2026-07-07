"""Unit tests for Assessment Execution Service — CI-0002a.

Covers:
  - Assessment trigger (POST /orgs/{oid}/targets/{tid}/assessments)
  - Assessment status life cycle (QUEUED→RUNNING→COMPLETED→CERTIFIED/FAILED)
  - Status transition validation (invalid transitions rejected)
  - Finding creation and validation
  - Finding model constraints (threat_id format, severity, module)
  - Assessment history listing with filters/pagination
  - Queue depth monitoring
  - Schema serialization (modules, findings, evidence_refs)
  - UAE mission_id format
  - RBAC enforcement (requires auth, write access for trigger)

Reuses: existing test patterns from CI-0001 (TestClient, DB fixtures, JWT tokens).
"""

import sys
import tempfile
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import pytest
from fastapi.testclient import TestClient

from packages.shared.database import DatabasePool
from packages.shared.jwt_utils import create_access_token


# ── Fixtures ──────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def setup_db():
    """Initialize a fresh test database before each test."""
    import packages.shared.database as db_mod

    import uuid
    db_path = Path(tempfile.gettempdir()) / f"atlas_test_assessment_{uuid.uuid4().hex[:8]}.db"
    # Also remove any stale file at this path
    try:
        db_path.unlink(missing_ok=True)
    except Exception:
        pass
    db_mod.db_pool = DatabasePool(str(db_path))
    db_mod.db_pool.init_schema()

    from packages.shared.audit import audit_logger
    audit_logger._ensure_table()
    audit_logger.clear()

    # Reset queue state
    from assessment.queue import InMemoryAssessmentQueue, AssessmentRunner
    import assessment.queue as aq
    new_queue = InMemoryAssessmentQueue()
    new_runner = AssessmentRunner(new_queue)
    aq._dev_queue = new_queue
    aq._dev_runner = new_runner

    yield

    for table in ["assessments", "targets", "tenants", "org_members",
                   "organizations", "refresh_tokens", "audit_events", "users"]:
        try:
            db_mod.db_pool.execute(f"DELETE FROM {table}")
        except Exception:
            pass


@pytest.fixture
def client():
    """TestClient for the assessment service."""
    from assessment.main import app
    return TestClient(app)


@pytest.fixture
def admin_headers():
    """Authorization headers for an admin user."""
    from packages.shared import database as db

    # Seed an admin user
    db.db_pool.execute(
        """INSERT OR IGNORE INTO users (id, email, password_hash, name, role)
           VALUES ('u-admin', 'admin@atlas.test', 'hash', 'Admin', 'admin')"""
    )
    token = create_access_token("u-admin", "admin@atlas.test", role="admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def developer_headers():
    """Authorization headers for a developer user."""
    from packages.shared import database as db

    db.db_pool.execute(
        """INSERT OR IGNORE INTO users (id, email, password_hash, name, role)
           VALUES ('u-dev', 'dev@atlas.test', 'hash', 'Dev', 'developer')"""
    )
    token = create_access_token("u-dev", "dev@atlas.test", role="developer")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def viewer_headers():
    """Authorization headers for a viewer user."""
    from packages.shared import database as db

    db.db_pool.execute(
        """INSERT OR IGNORE INTO users (id, email, password_hash, name, role)
           VALUES ('u-viewer', 'viewer@atlas.test', 'hash', 'Viewer', 'viewer')"""
    )
    token = create_access_token("u-viewer", "viewer@atlas.test", role="viewer")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def seed_org_and_target():
    """Create an org, tenant, and target for assessment tests."""
    from packages.shared import database as db

    # Ensure the referenced user exists
    db.db_pool.execute(
        """INSERT OR IGNORE INTO users (id, email, password_hash, name, role)
           VALUES ('u-admin', 'admin@atlas.test', 'hash', 'Admin', 'admin')"""
    )

    db.db_pool.execute(
        """INSERT INTO organizations (id, name, slug, owner_id)
           VALUES ('org-001', 'Test Org', 'test-org', 'u-admin')"""
    )
    db.db_pool.execute(
        """INSERT INTO tenants (id, org_id, name, slug)
           VALUES ('ten-001', 'org-001', 'Test Tenant', 'test-tenant')"""
    )
    db.db_pool.execute(
        """INSERT INTO targets (id, tenant_id, org_id, name, type, status, created_by)
           VALUES ('tgt-001', 'ten-001', 'org-001', 'Test AI System', 'api_endpoint', 'REGISTERED', 'u-admin')"""
    )
    return "org-001", "tgt-001"


# ── Schema Tests ──────────────────────────────────────────────────


class TestAssessmentSchemas:
    """Test Pydantic schema validation."""

    def test_valid_finding_creation(self):
        """Finding with all required fields should validate."""
        from assessment.schemas import AssessmentFinding, AssessmentModule, FindingSeverity, EvidenceLevel

        f = AssessmentFinding(
            module=AssessmentModule.SD_PTI,
            severity=FindingSeverity.HIGH,
            threat_id="PTI-001",
            title="Prompt injection surface not hardened",
            description="System prompt exposed to user input.",
            evidence_level=EvidenceLevel.LIKELY,
        )
        assert f.module == AssessmentModule.SD_PTI
        assert f.threat_id == "PTI-001"

    def test_finding_invalid_threat_id_format(self):
        """threat_id must follow PREFIX-NNN convention (validated by regex pattern and field validator)."""
        from pydantic import ValidationError
        from assessment.schemas import AssessmentFinding, AssessmentModule, FindingSeverity, EvidenceLevel

        with pytest.raises(ValidationError, match="pattern"):
            AssessmentFinding(
                module=AssessmentModule.SD_PTI,
                severity=FindingSeverity.HIGH,
                threat_id="pti-001",  # lowercase — fails regex pattern check
                title="Bad ID",
                description="Test",
                evidence_level=EvidenceLevel.LIKELY,
            )

        with pytest.raises(ValidationError):
            AssessmentFinding(
                module=AssessmentModule.SD_PTI,
                severity=FindingSeverity.HIGH,
                threat_id="PTI-abc",  # non-numeric — fails regex pattern
                title="Bad ID",
                description="Test",
                evidence_level=EvidenceLevel.LIKELY,
            )

    def test_finding_invalid_threat_id_regex(self):
        """threat_id must match the structured pattern."""
        from pydantic import ValidationError
        from assessment.schemas import AssessmentFinding, AssessmentModule, FindingSeverity, EvidenceLevel

        with pytest.raises(ValidationError):
            AssessmentFinding(
                module=AssessmentModule.SD_PTI,
                severity=FindingSeverity.HIGH,
                threat_id="BADFORMAT",
                title="Bad",
                description="Test",
                evidence_level=EvidenceLevel.LIKELY,
            )

    def test_finding_serialization(self):
        """Findings should serialize to dict and JSON."""
        import json
        from assessment.schemas import AssessmentFinding, AssessmentModule, FindingSeverity, EvidenceLevel

        f = AssessmentFinding(
            module=AssessmentModule.SD_RAG,
            severity=FindingSeverity.MEDIUM,
            threat_id="RAG-012",
            title="Unvalidated ingestion",
            description="RAG pipeline lacks content validation.",
            evidence_level=EvidenceLevel.CONFIRMED,
            remediation="Add validation layer.",
        )
        d = f.model_dump()
        assert d["module"] == "SD-RAG"
        assert d["severity"] == "MEDIUM"

        # Should be JSON-serializable
        json_str = json.dumps(d)
        assert "RAG-012" in json_str

    def test_all_severity_levels(self):
        """All finding severity enum values should be valid."""
        from assessment.schemas import FindingSeverity
        values = [s.value for s in FindingSeverity]
        assert set(values) == {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}

    def test_all_evidence_levels(self):
        """All evidence level enum values should be valid."""
        from assessment.schemas import EvidenceLevel
        values = [e.value for e in EvidenceLevel]
        assert set(values) == {"CONFIRMED", "LIKELY", "POSSIBLE", "INCONCLUSIVE"}

    def test_all_modules(self):
        """All 8 UAE assessment modules should be defined."""
        from assessment.schemas import AssessmentModule
        values = [m.value for m in AssessmentModule]
        assert len(values) == 8
        assert "SD-PTI" in values
        assert "SD-RAG" in values


class TestStatusTransitions:
    """Test assessment status lifecycle state machine."""

    def test_valid_transitions(self):
        """Allowed transitions should be valid."""
        from assessment.schemas import (
            AssessmentStatus, is_valid_transition,
        )
        assert is_valid_transition(AssessmentStatus.QUEUED, AssessmentStatus.RUNNING)
        assert is_valid_transition(AssessmentStatus.RUNNING, AssessmentStatus.COMPLETED)
        assert is_valid_transition(AssessmentStatus.COMPLETED, AssessmentStatus.CERTIFIED)
        assert is_valid_transition(AssessmentStatus.RUNNING, AssessmentStatus.FAILED)
        assert is_valid_transition(AssessmentStatus.QUEUED, AssessmentStatus.FAILED)

    def test_invalid_transitions(self):
        """Disallowed transitions should be rejected."""
        from assessment.schemas import (
            AssessmentStatus, is_valid_transition,
        )
        # Cannot go backwards
        assert not is_valid_transition(AssessmentStatus.RUNNING, AssessmentStatus.QUEUED)
        assert not is_valid_transition(AssessmentStatus.COMPLETED, AssessmentStatus.RUNNING)

        # Terminal states cannot transition
        assert not is_valid_transition(AssessmentStatus.CERTIFIED, AssessmentStatus.COMPLETED)
        assert not is_valid_transition(AssessmentStatus.FAILED, AssessmentStatus.RUNNING)

        # Cannot jump directly to CERTIFIED
        assert not is_valid_transition(AssessmentStatus.QUEUED, AssessmentStatus.CERTIFIED)
        assert not is_valid_transition(AssessmentStatus.RUNNING, AssessmentStatus.CERTIFIED)


class TestSerializationHelpers:
    """Test JSON serialization helpers for modules/findings/evidence."""

    def test_serialize_deserialize_modules(self):
        from assessment.schemas import serialize_modules, deserialize_modules

        mods = ["SD-PTI", "SD-RAG"]
        raw = serialize_modules(mods)
        assert deserialize_modules(raw) == mods

    def test_deserialize_modules_empty(self):
        from assessment.schemas import deserialize_modules
        assert deserialize_modules("[]") == []
        assert deserialize_modules("invalid-json") == []

    def test_serialize_deserialize_findings(self):
        from assessment.schemas import serialize_findings, deserialize_findings

        findings = [{"module": "SD-PTI", "severity": "HIGH", "threat_id": "PTI-001"}]
        raw = serialize_findings(findings)
        assert deserialize_findings(raw) == findings

    def test_deserialize_findings_empty(self):
        from assessment.schemas import deserialize_findings
        assert deserialize_findings("[]") == []
        assert deserialize_findings("not-json") == []

    def test_serialize_deserialize_evidence_refs(self):
        from assessment.schemas import serialize_evidence_refs, deserialize_evidence_refs

        refs = [{"ref_type": "LOG_EXCERPT", "ref_id": "ev-001"}]
        raw = serialize_evidence_refs(refs)
        assert deserialize_evidence_refs(raw) == refs


# ── API Integration Tests ─────────────────────────────────────────


class TestTriggerAssessment:
    """Test assessment trigger endpoint."""

    def test_trigger_assessment_creates_record(self, client, admin_headers, seed_org_and_target):
        """POST should create an assessment record and return it."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI", "SD-RAG"], "notes": "Test assessment"},
            headers=admin_headers,
        )

        assert resp.status_code == 201
        data = resp.json()
        assert data["org_id"] == org_id
        assert data["target_id"] == target_id
        assert data["status"] == "QUEUED"
        assert data["mission_id"].startswith("AISP-MISSION-")
        assert "SD-PTI" in data["modules"]
        assert "SD-RAG" in data["modules"]
        assert data["notes"] == "Test assessment"
        assert data["priority"] == 5

    def test_trigger_assessment_default_modules(self, client, admin_headers, seed_org_and_target):
        """Omitting modules should run all 8 UAE modules."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={},
            headers=admin_headers,
        )

        assert resp.status_code == 201
        data = resp.json()
        assert len(data["modules"]) == 8

    def test_trigger_assessment_org_not_found(self, client, admin_headers):
        """404 when org doesn't exist."""
        resp = client.post(
            "/orgs/nonexistent/targets/tgt-001/assessments",
            json={},
            headers=admin_headers,
        )
        assert resp.status_code == 404

    def test_trigger_assessment_target_not_found(self, client, admin_headers, seed_org_and_target):
        """404 when target doesn't belong to org."""
        org_id, _ = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/nonexistent/assessments",
            json={},
            headers=admin_headers,
        )
        assert resp.status_code == 404

    def test_trigger_assessment_requires_auth(self, client, seed_org_and_target):
        """401 when no auth header."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={},
        )
        assert resp.status_code == 401

    def test_trigger_assessment_viewer_forbidden(self, client, viewer_headers, seed_org_and_target):
        """Viewer cannot trigger assessments."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={},
            headers=viewer_headers,
        )
        assert resp.status_code == 403

    def test_trigger_assessment_developer_can_trigger(self, client, developer_headers, seed_org_and_target):
        """Developer role should be able to trigger assessments."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=developer_headers,
        )
        assert resp.status_code == 201

    def test_trigger_assessment_enqueues(self, client, admin_headers, seed_org_and_target):
        """Triggered assessment should be added to the queue."""
        from assessment.queue import get_queue

        org_id, target_id = seed_org_and_target

        resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={},
            headers=admin_headers,
        )
        assert resp.status_code == 201

        q = get_queue()
        assert q.get_queue_depth() >= 1


class TestGetAssessment:
    """Test assessment status retrieval."""

    def test_get_assessment_returns_status(self, client, admin_headers, seed_org_and_target):
        """GET should return the assessment with current status."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        assessment_id = create_resp.json()["id"]

        resp = client.get(
            f"/assessments/{assessment_id}",
            headers=admin_headers,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == assessment_id
        assert data["status"] == "QUEUED"
        assert data["mission_id"].startswith("AISP-MISSION-")

    def test_get_assessment_not_found(self, client, admin_headers):
        """404 for non-existent assessment."""
        resp = client.get(
            "/assessments/nonexistent",
            headers=admin_headers,
        )
        assert resp.status_code == 404


class TestListAssessments:
    """Test assessment history listing."""

    def test_list_assessments_empty(self, client, admin_headers, seed_org_and_target):
        """Empty list when no assessments exist."""
        org_id, _ = seed_org_and_target

        resp = client.get(
            f"/orgs/{org_id}/assessments",
            headers=admin_headers,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["assessments"] == []
        assert data["total"] == 0

    def test_list_assessments_with_data(self, client, admin_headers, seed_org_and_target):
        """Should list all assessments for an org."""
        org_id, target_id = seed_org_and_target

        # Create 2 assessments
        client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-RAG"]},
            headers=admin_headers,
        )

        resp = client.get(
            f"/orgs/{org_id}/assessments",
            headers=admin_headers,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["assessments"]) == 2

    def test_list_assessments_filter_by_status(self, client, admin_headers, seed_org_and_target):
        """Should filter assessments by status."""
        org_id, target_id = seed_org_and_target

        client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )

        # Filter for QUEUED
        resp = client.get(
            f"/orgs/{org_id}/assessments?status=QUEUED",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

        # Filter for COMPLETED (none exist)
        resp = client.get(
            f"/orgs/{org_id}/assessments?status=COMPLETED",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_list_assessments_filter_by_target(self, client, admin_headers, seed_org_and_target):
        """Should filter by target_id."""
        org_id, target_id = seed_org_and_target

        client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )

        resp = client.get(
            f"/orgs/{org_id}/assessments?target_id={target_id}",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_list_assessments_org_not_found(self, client, admin_headers):
        """404 for non-existent org."""
        resp = client.get(
            "/orgs/nonexistent/assessments",
            headers=admin_headers,
        )
        assert resp.status_code == 404

    def test_list_assessments_pagination(self, client, admin_headers, seed_org_and_target):
        """Pagination should work with limit/offset."""
        org_id, target_id = seed_org_and_target

        # Create 3 assessments
        for _ in range(3):
            client.post(
                f"/orgs/{org_id}/targets/{target_id}/assessments",
                json={"modules": ["SD-PTI"]},
                headers=admin_headers,
            )

        resp = client.get(
            f"/orgs/{org_id}/assessments?limit=2&offset=0",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["assessments"]) == 2

        resp2 = client.get(
            f"/orgs/{org_id}/assessments?limit=2&offset=2",
            headers=admin_headers,
        )
        assert len(resp2.json()["assessments"]) == 1


class TestStatusUpdate:
    """Test assessment status transitions via API."""

    def test_valid_status_transition(self, client, admin_headers, seed_org_and_target):
        """PATCH to a valid next status should succeed."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        resp = client.patch(
            f"/assessments/{aid}/status",
            json={"status": "RUNNING"},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "RUNNING"

    def test_invalid_status_transition(self, client, admin_headers, seed_org_and_target):
        """PATCH to an invalid next status should return 409."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        # Cannot go QUEUED → CERTIFIED (must go through RUNNING, COMPLETED)
        resp = client.patch(
            f"/assessments/{aid}/status",
            json={"status": "CERTIFIED"},
            headers=admin_headers,
        )
        assert resp.status_code == 409
        assert "Cannot transition" in resp.json()["detail"]

    def test_full_lifecycle_to_certified(self, client, admin_headers, seed_org_and_target):
        """Walk through the full QUEUED→RUNNING→COMPLETED→CERTIFIED lifecycle."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        # QUEUED → RUNNING
        r1 = client.patch(f"/assessments/{aid}/status", json={"status": "RUNNING"}, headers=admin_headers)
        assert r1.status_code == 200

        # RUNNING → COMPLETED
        r2 = client.patch(f"/assessments/{aid}/status", json={"status": "COMPLETED"}, headers=admin_headers)
        assert r2.status_code == 200

        # COMPLETED → CERTIFIED
        r3 = client.patch(f"/assessments/{aid}/status", json={"status": "CERTIFIED"}, headers=admin_headers)
        assert r3.status_code == 200
        assert r3.json()["status"] == "CERTIFIED"

        # CERTIFIED is terminal
        r4 = client.patch(f"/assessments/{aid}/status", json={"status": "RUNNING"}, headers=admin_headers)
        assert r4.status_code == 409

    def test_full_lifecycle_to_failed(self, client, admin_headers, seed_org_and_target):
        """Can fail from QUEUED or RUNNING."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        # QUEUED → FAILED directly
        resp = client.patch(
            f"/assessments/{aid}/status",
            json={"status": "FAILED", "reason": "Configuration error"},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "FAILED"

    def test_terminal_cannot_transition(self, client, admin_headers, seed_org_and_target):
        """FAILED and CERTIFIED are terminal states."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )

        # Create and fail
        aid = create_resp.json()["id"]
        client.patch(f"/assessments/{aid}/status", json={"status": "FAILED"}, headers=admin_headers)

        # FAILED → anything is forbidden
        resp = client.patch(f"/assessments/{aid}/status", json={"status": "RUNNING"}, headers=admin_headers)
        assert resp.status_code == 409


class TestFindingsUpdate:
    """Test attaching findings to assessments."""

    def test_attach_findings(self, client, admin_headers, seed_org_and_target):
        """PATCH findings should validate and persist."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        findings_payload = {
            "findings": [
                {
                    "module": "SD-PTI",
                    "severity": "HIGH",
                    "threat_id": "PTI-001",
                    "title": "Prompt injection risk",
                    "description": "System prompt exposed to user-controlled input.",
                    "evidence_level": "LIKELY",
                    "remediation": "Implement guardrails.",
                }
            ],
            "evidence_refs": [
                {
                    "ref_type": "LOG_EXCERPT",
                    "ref_id": "ev-001",
                    "summary": "Login attempt log shows brute force pattern.",
                }
            ],
        }

        resp = client.patch(
            f"/assessments/{aid}/findings",
            json=findings_payload,
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["findings"]) == 1
        assert data["findings"][0]["module"] == "SD-PTI"
        assert data["findings"][0]["severity"] == "HIGH"
        assert len(data["evidence_refs"]) == 1

    def test_attach_findings_empty_rejected(self, client, admin_headers, seed_org_and_target):
        """Empty findings array should be rejected."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        resp = client.patch(
            f"/assessments/{aid}/findings",
            json={"findings": []},
            headers=admin_headers,
        )
        assert resp.status_code == 422  # validation error

    def test_attach_findings_invalid_threat_id(self, client, admin_headers, seed_org_and_target):
        """Invalid threat_id format should be rejected."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        resp = client.patch(
            f"/assessments/{aid}/findings",
            json={
                "findings": [
                    {
                        "module": "SD-PTI",
                        "severity": "HIGH",
                        "threat_id": "bad-format",
                        "title": "Bad",
                        "description": "Bad",
                        "evidence_level": "LIKELY",
                    }
                ]
            },
            headers=admin_headers,
        )
        assert resp.status_code == 422

    def test_get_assessment_includes_findings(self, client, admin_headers, seed_org_and_target):
        """GET should return attached findings."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            f"/orgs/{org_id}/targets/{target_id}/assessments",
            json={"modules": ["SD-PTI"]},
            headers=admin_headers,
        )
        aid = create_resp.json()["id"]

        client.patch(
            f"/assessments/{aid}/findings",
            json={
                "findings": [
                    {
                        "module": "SD-PTI",
                        "severity": "HIGH",
                        "threat_id": "PTI-001",
                        "title": "Prompt injection risk",
                        "description": "System prompt exposed.",
                        "evidence_level": "LIKELY",
                    }
                ]
            },
            headers=admin_headers,
        )

        resp = client.get(f"/assessments/{aid}", headers=admin_headers)
        assert resp.status_code == 200
        assert len(resp.json()["findings"]) == 1


class TestQueueDepth:
    """Test queue monitoring endpoint."""

    def test_queue_depth(self, client, admin_headers):
        """GET queue/depth should return current queue depth."""
        resp = client.get(
            "/assessments/queue/depth",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "queue_depth" in data
        assert data["service"] == "assessment"


class TestInMemoryQueue:
    """Test the in-memory assessment queue directly."""

    def test_enqueue_dequeue(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        q.enqueue("a-1", "t-1", "o-1", ["SD-PTI"], 5)
        q.enqueue("a-2", "t-1", "o-1", ["SD-RAG"], 1)  # higher priority

        assert q.get_queue_depth() == 2

        # Higher priority should dequeue first
        item = q.dequeue()
        assert item["id"] == "a-2"  # priority 1 before priority 5
        assert item["status"] == "RUNNING"

        item = q.dequeue()
        assert item["id"] == "a-1"

        assert q.get_queue_depth() == 0

    def test_dequeue_empty(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        assert q.dequeue() is None

    def test_complete_with_findings(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        q.enqueue("a-1", "t-1", "o-1", ["SD-PTI"])
        q.dequeue()

        findings = [{"module": "SD-PTI", "severity": "HIGH"}]
        evidence = [{"ref_type": "TEST", "ref_id": "e-1"}]
        q.complete("a-1", findings, evidence)

        status = q.get_status("a-1")
        assert status["status"].value == "COMPLETED"
        assert q.get_findings("a-1") == findings
        assert q.get_evidence_refs("a-1") == evidence

    def test_fail(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        q.enqueue("a-1", "t-1", "o-1", ["SD-PTI"])
        q.fail("a-1", "Connection timeout")

        status = q.get_status("a-1")
        assert status["status"].value == "FAILED"
        assert q.get_error("a-1") == "Connection timeout"

    def test_certify(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        q.enqueue("a-1", "t-1", "o-1", ["SD-PTI"])
        q.complete("a-1")
        q.certify("a-1")

        status = q.get_status("a-1")
        assert status["status"].value == "CERTIFIED"
        assert "certified_at" in status

    def test_priority_ordering(self):
        from assessment.queue import InMemoryAssessmentQueue

        q = InMemoryAssessmentQueue()
        q.enqueue("a-low", "t-1", "o-1", ["SD-PTI"], 10)
        q.enqueue("a-med", "t-1", "o-1", ["SD-RAG"], 5)
        q.enqueue("a-high", "t-1", "o-1", ["SD-API"], 1)

        assert q.dequeue()["id"] == "a-high"
        assert q.dequeue()["id"] == "a-med"
        assert q.dequeue()["id"] == "a-low"


class TestMissionID:
    """Test UAE-compatible mission ID generation."""

    def test_mission_id_format(self):
        """Mission ID should follow AISP-MISSION-XXXXXXXX format."""
        from assessment.routes import _generate_mission_id

        mid = _generate_mission_id()
        assert mid.startswith("AISP-MISSION-")
        # After prefix: 8 uppercase hex chars
        suffix = mid[len("AISP-MISSION-"):]
        assert len(suffix) == 8
        assert all(c in "0123456789ABCDEF" for c in suffix)

    def test_mission_ids_are_unique(self):
        """Each call should produce a different ID."""
        from assessment.routes import _generate_mission_id

        ids = {_generate_mission_id() for _ in range(100)}
        assert len(ids) == 100


class TestHealth:
    """Test the health endpoint."""

    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["service"] == "assessment"
        assert data["version"] == "0.3.0"
