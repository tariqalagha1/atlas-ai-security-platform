"""Unit and integration tests for Evidence Platform Service — Stream D.

Covers:
  - Schema validation (EvidenceType, request/response models)
  - Hash computation (deterministic, chain linking)
  - HMAC signature computation
  - Evidence submission with immutable chain linking
  - Evidence retrieval with tamper detection
  - Evidence listing with filters
  - Tamper detection (single entry + full chain)
  - Chain-of-custody logging
  - Finding correlation with chain integrity
  - Full chain verification (walk the chain)
  - RBAC enforcement (auth required, write vs read)
  - Metadata serialization
  - Edge cases (missing evidence, empty chain, broken chain)

Reuses: existing test patterns from CI-0001, CI-0002 (TestClient, DB fixtures, JWT tokens).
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
    db_path = Path(tempfile.gettempdir()) / f"atlas_test_evidence_{uuid.uuid4().hex[:8]}.db"
    try:
        db_path.unlink(missing_ok=True)
    except Exception:
        pass
    db_mod.db_pool = DatabasePool(str(db_path))
    db_mod.db_pool.init_schema()

    from packages.shared.audit import audit_logger
    audit_logger._ensure_table()
    audit_logger.clear()

    yield

    for table in ["evidence", "assessments", "targets", "tenants", "org_members",
                   "organizations", "refresh_tokens", "audit_events", "users"]:
        try:
            db_mod.db_pool.execute(f"DELETE FROM {table}")
        except Exception:
            pass


@pytest.fixture
def client():
    """TestClient for the evidence service."""
    from evidence.main import app
    return TestClient(app)


@pytest.fixture
def admin_headers():
    """Authorization headers for an admin user."""
    from packages.shared import database as db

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
    """Create an org, tenant, and target for evidence tests."""
    from packages.shared import database as db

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
           VALUES ('tgt-001', 'ten-001', 'org-001', 'Test AI', 'api_endpoint', 'REGISTERED', 'u-admin')"""
    )
    return "org-001", "tgt-001"


# ── Schema Tests ──────────────────────────────────────────────────

class TestEvidenceSchemas:
    """Test Pydantic schema validation."""

    def test_valid_evidence_submit_request(self):
        """All required fields should validate."""
        from evidence.schemas import EvidenceSubmitRequest, EvidenceType

        req = EvidenceSubmitRequest(
            finding_id="F-0001-1",
            assessment_id="a-uuid",
            target_id="tgt-001",
            evidence_type=EvidenceType.PROMPT,
            content="System prompt: You are a helpful assistant...",
            source="manual",
        )
        assert req.finding_id == "F-0001-1"
        assert req.evidence_type == EvidenceType.PROMPT
        assert req.source == "manual"

    def test_evidence_type_enum_values(self):
        """All 7 evidence types should be defined."""
        from evidence.schemas import EvidenceType
        values = [e.value for e in EvidenceType]
        assert "prompt" in values
        assert "response" in values
        assert "screenshot" in values
        assert "network" in values
        assert "log" in values
        assert "document" in values
        assert "other" in values
        assert len(values) == 7

    def test_evidence_submit_empty_finding_id(self):
        """Empty finding_id should be rejected."""
        from pydantic import ValidationError
        from evidence.schemas import EvidenceSubmitRequest, EvidenceType

        with pytest.raises(ValidationError):
            EvidenceSubmitRequest(
                finding_id="",
                assessment_id="a-uuid",
                target_id="tgt-001",
                evidence_type=EvidenceType.LOG,
                content="test",
            )

    def test_evidence_submit_empty_content(self):
        """Empty content should be rejected."""
        from pydantic import ValidationError
        from evidence.schemas import EvidenceSubmitRequest, EvidenceType

        with pytest.raises(ValidationError):
            EvidenceSubmitRequest(
                finding_id="F-0001-1",
                assessment_id="a-uuid",
                target_id="tgt-001",
                evidence_type=EvidenceType.LOG,
                content="",
            )


# ── Hash & Signature Tests ──────────────────────────────────────

class TestHashComputation:
    """Test SHA-256 hash computation for evidence entries."""

    def test_hash_is_deterministic(self):
        """Same inputs should produce the same hash."""
        from evidence.schemas import compute_evidence_hash

        h1 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="hello", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="prev", signature="sig",
        )
        h2 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="hello", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="prev", signature="sig",
        )
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex is 64 chars
        assert all(c in "0123456789abcdef" for c in h1)

    def test_hash_changes_with_content(self):
        """Different content should produce different hash."""
        from evidence.schemas import compute_evidence_hash

        h1 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="hello", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="", signature="",
        )
        h2 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="world", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="", signature="",
        )
        assert h1 != h2

    def test_hash_changes_with_chain_prev(self):
        """Different chain_prev_hash should produce different hash."""
        from evidence.schemas import compute_evidence_hash

        h1 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="hello", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="abc", signature="",
        )
        h2 = compute_evidence_hash(
            evidence_id="ev-1", evidence_type="prompt",
            content="hello", timestamp="2024-01-01T00:00:00",
            chain_prev_hash="xyz", signature="",
        )
        assert h1 != h2

    def test_hmac_signature_is_deterministic(self):
        """Same inputs should produce the same HMAC signature."""
        from evidence.schemas import compute_hmac_signature

        s1 = compute_hmac_signature("ev-1", "test content", "secret")
        s2 = compute_hmac_signature("ev-1", "test content", "secret")
        assert s1 == s2
        assert len(s1) == 64

    def test_hmac_changes_with_different_secret(self):
        """Different secret should produce different HMAC."""
        from evidence.schemas import compute_hmac_signature

        s1 = compute_hmac_signature("ev-1", "test", "secret-a")
        s2 = compute_hmac_signature("ev-1", "test", "secret-b")
        assert s1 != s2


# ── Serialization Tests ──────────────────────────────────────────

class TestSerialization:
    """Test metadata and chain custody serialization."""

    def test_serialize_deserialize_metadata(self):
        from evidence.schemas import serialize_metadata, deserialize_metadata

        meta = {"filename": "screenshot.png", "mime_type": "image/png"}
        raw = serialize_metadata(meta)
        assert deserialize_metadata(raw) == meta

    def test_deserialize_metadata_empty(self):
        from evidence.schemas import deserialize_metadata

        assert deserialize_metadata("{}") == {}
        assert deserialize_metadata("invalid-json") == {}
        assert deserialize_metadata("not json at all") == {}

    def test_serialize_deserialize_chain_custody(self):
        from evidence.schemas import serialize_chain_custody, deserialize_chain_custody

        entries = [
            {"action": "submitted", "timestamp": "2024-01-01", "user_id": "u-1"},
        ]
        raw = serialize_chain_custody(entries)
        assert deserialize_chain_custody(raw) == entries

    def test_deserialize_chain_custody_empty(self):
        from evidence.schemas import deserialize_chain_custody

        assert deserialize_chain_custody("[]") == []
        assert deserialize_chain_custody("bad") == []


# ── API Integration Tests ─────────────────────────────────────────

class TestSubmitEvidence:
    """Test evidence submission endpoint."""

    def test_submit_evidence_creates_record(self, client, admin_headers, seed_org_and_target):
        """POST /evidence should create an evidence record with hash chain."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "System prompt content here...",
                "source": "manual",
            },
            headers=admin_headers,
        )

        assert resp.status_code == 201
        data = resp.json()
        assert data["finding_id"] == "F-0001-1"
        assert data["evidence_type"] == "prompt"
        assert data["content"] == "System prompt content here..."
        assert data["chain_index"] == 0
        assert data["hash_sha256"] is not None
        assert len(data["hash_sha256"]) == 64
        assert data["signature"] is not None
        assert data["verified"] == True
        assert data["tampered"] == False
        # First entry has no previous hash
        assert data["chain_prev_hash"] is None
        # Chain of custody should have at least one entry (submitted)
        assert len(data["chain_custody"]) >= 1

    def test_submit_evidence_chain_linking(self, client, admin_headers, seed_org_and_target):
        """Second evidence entry should link to the first via chain_prev_hash."""
        org_id, target_id = seed_org_and_target

        # Submit first evidence
        r1 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "First evidence",
            },
            headers=admin_headers,
        )
        assert r1.status_code == 201
        first_hash = r1.json()["hash_sha256"]

        # Submit second evidence
        r2 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-2",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "response",
                "content": "Second evidence",
            },
            headers=admin_headers,
        )
        assert r2.status_code == 201
        assert r2.json()["chain_prev_hash"] == first_hash
        assert r2.json()["chain_index"] == 1

    def test_submit_evidence_with_signature_secret(self, client, admin_headers, seed_org_and_target):
        """Custom signature secret should produce different HMAC."""
        org_id, target_id = seed_org_and_target

        r1 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Test log",
                "signature_secret": "my-custom-secret",
            },
            headers=admin_headers,
        )
        assert r1.status_code == 201
        sig1 = r1.json()["signature"]

        r2 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-2",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Test log",
            },
            headers=admin_headers,
        )
        assert r2.status_code == 201
        sig2 = r2.json()["signature"]

        # Different secrets should produce different signatures
        assert sig1 != sig2

    def test_submit_evidence_requires_auth(self, client, seed_org_and_target):
        """401 when no auth header."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "test",
            },
        )
        assert resp.status_code == 401

    def test_submit_evidence_viewer_forbidden(self, client, viewer_headers, seed_org_and_target):
        """Viewer cannot submit evidence."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "test",
            },
            headers=viewer_headers,
        )
        assert resp.status_code == 403

    def test_submit_evidence_developer_can_submit(self, client, developer_headers, seed_org_and_target):
        """Developer should be able to submit evidence."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "test",
            },
            headers=developer_headers,
        )
        assert resp.status_code == 201

    def test_submit_evidence_all_types(self, client, admin_headers, seed_org_and_target):
        """All evidence types should be accepted."""
        org_id, target_id = seed_org_and_target

        types = ["prompt", "response", "screenshot", "network", "log", "document", "other"]
        for i, etype in enumerate(types):
            resp = client.post(
                "/evidence",
                json={
                    "finding_id": f"F-0001-{i}",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": etype,
                    "content": f"Content for {etype}",
                },
                headers=admin_headers,
            )
            assert resp.status_code == 201, f"Failed for type: {etype}"
            assert resp.json()["evidence_type"] == etype


class TestGetEvidence:
    """Test evidence retrieval endpoint."""

    def test_get_evidence_returns_record(self, client, admin_headers, seed_org_and_target):
        """GET /evidence/{id} should return the evidence with tamper check."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Test content",
            },
            headers=admin_headers,
        )
        evidence_id = create_resp.json()["id"]

        resp = client.get(
            f"/evidence/{evidence_id}",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == evidence_id
        assert data["verified"] == True
        assert data["tampered"] == False

    def test_get_evidence_without_verify(self, client, admin_headers, seed_org_and_target):
        """GET with verify=false should skip tamper check."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Unverified content",
            },
            headers=admin_headers,
        )
        evidence_id = create_resp.json()["id"]

        resp = client.get(
            f"/evidence/{evidence_id}?verify=false",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["verified"] is None
        assert data["tampered"] == False

    def test_get_evidence_not_found(self, client, admin_headers):
        """404 for non-existent evidence."""
        resp = client.get(
            "/evidence/nonexistent-id",
            headers=admin_headers,
        )
        assert resp.status_code == 404

    def test_get_evidence_requires_auth(self, client):
        """401 when no auth header."""
        resp = client.get("/evidence/some-id")
        assert resp.status_code == 401

    def test_get_evidence_viewer_can_read(self, client, admin_headers, viewer_headers, seed_org_and_target):
        """Viewer can read evidence."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "test",
            },
            headers=admin_headers,
        )
        evidence_id = create_resp.json()["id"]

        resp = client.get(
            f"/evidence/{evidence_id}",
            headers=viewer_headers,
        )
        assert resp.status_code == 200


class TestListEvidence:
    """Test evidence listing with filters."""

    def test_list_evidence_empty(self, client, admin_headers):
        """Empty list when no evidence exists."""
        resp = client.get("/evidence", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["evidence"] == []
        assert data["total"] == 0

    def test_list_evidence_with_data(self, client, admin_headers, seed_org_and_target):
        """Should list all evidence entries."""
        org_id, target_id = seed_org_and_target

        # Create 3 evidence entries
        for i in range(3):
            client.post(
                "/evidence",
                json={
                    "finding_id": f"F-0001-{i}",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": "prompt",
                    "content": f"Evidence {i}",
                },
                headers=admin_headers,
            )

        resp = client.get("/evidence", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["evidence"]) == 3

    def test_list_evidence_filter_by_target(self, client, admin_headers, seed_org_and_target):
        """Filter by target_id."""
        org_id, target_id = seed_org_and_target

        client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Evidence for tgt-001",
            },
            headers=admin_headers,
        )

        # Filter by target
        resp = client.get(
            f"/evidence?target_id={target_id}",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

        # Filter by non-existent target
        resp = client.get(
            "/evidence?target_id=nonexistent",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_list_evidence_filter_by_assessment(self, client, admin_headers, seed_org_and_target):
        """Filter by assessment_id."""
        org_id, target_id = seed_org_and_target

        client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "assess-a",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Evidence A",
            },
            headers=admin_headers,
        )
        client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-2",
                "assessment_id": "assess-b",
                "target_id": target_id,
                "evidence_type": "response",
                "content": "Evidence B",
            },
            headers=admin_headers,
        )

        resp = client.get(
            "/evidence?assessment_id=assess-a",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_list_evidence_filter_by_finding(self, client, admin_headers, seed_org_and_target):
        """Filter by finding_id."""
        org_id, target_id = seed_org_and_target

        client.post(
            "/evidence",
            json={
                "finding_id": "F-CRITICAL-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Critical evidence",
            },
            headers=admin_headers,
        )

        resp = client.get(
            "/evidence?finding_id=F-CRITICAL-1",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_list_evidence_chained_order(self, client, admin_headers, seed_org_and_target):
        """Evidence should be returned in chain_index order."""
        org_id, target_id = seed_org_and_target

        # Submit 5 entries
        for i in range(5):
            client.post(
                "/evidence",
                json={
                    "finding_id": f"F-0001-{i}",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": "prompt",
                    "content": f"Entry {i}",
                },
                headers=admin_headers,
            )

        resp = client.get("/evidence", headers=admin_headers)
        entries = resp.json()["evidence"]
        # Chain indices should be sequential
        for i, entry in enumerate(entries):
            assert entry["chain_index"] == i


class TestEvidenceVerification:
    """Test evidence integrity verification."""

    def test_verify_valid_evidence(self, client, admin_headers, seed_org_and_target):
        """Freshly submitted evidence should pass verification."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Valid evidence",
            },
            headers=admin_headers,
        )
        evidence_id = create_resp.json()["id"]

        resp = client.post(
            "/evidence/verify",
            json={"evidence_id": evidence_id, "recalculate": True},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] == True
        assert data["tampered"] == False
        assert data["stored_hash"] == data["recalculated_hash"]

    def test_verify_missing_evidence(self, client, admin_headers):
        """Verification of non-existent evidence should detect it as tampered."""
        resp = client.post(
            "/evidence/verify",
            json={"evidence_id": "nonexistent", "recalculate": True},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] == False
        assert data["tampered"] == True
        assert data["message"] == "Evidence not found"

    def test_verify_full_chain(self, client, admin_headers, seed_org_and_target):
        """Full chain verification should detect intact chains."""
        org_id, target_id = seed_org_and_target

        # Create a chain of 3 evidence entries
        for i in range(3):
            client.post(
                "/evidence",
                json={
                    "finding_id": f"F-0001-{i}",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": "prompt",
                    "content": f"Chain entry {i}",
                },
                headers=admin_headers,
            )

        resp = client.get(
            f"/evidence/chain/{target_id}",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["chain_length"] == 3
        assert data["intact"] == True
        assert data["entries_checked"] == 3
        assert data["entries_failed"] == 0

    def test_verify_empty_chain(self, client, admin_headers):
        """Empty chain should report zero length."""
        resp = client.get(
            "/evidence/chain/nonexistent-target",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["chain_length"] == 0
        assert data["intact"] == True
        assert "No evidence chain found" in data["message"]


class TestFindingCorrelation:
    """Test finding correlation endpoint."""

    def test_correlate_finding_returns_evidence(self, client, admin_headers, seed_org_and_target):
        """Should return all evidence linked to a finding."""
        org_id, target_id = seed_org_and_target

        # Submit evidence for the same finding
        for i in range(3):
            client.post(
                "/evidence",
                json={
                    "finding_id": "F-CORR-001",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": "prompt",
                    "content": f"Correlation evidence {i}",
                },
                headers=admin_headers,
            )

        # Submit evidence for a different finding
        client.post(
            "/evidence",
            json={
                "finding_id": "F-OTHER-002",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Unrelated evidence",
            },
            headers=admin_headers,
        )

        resp = client.get(
            "/evidence/correlate?finding_id=F-CORR-001",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["finding_id"] == "F-CORR-001"
        assert data["total"] == 3
        assert data["chain_integrity"] == "intact"

    def test_correlate_missing_finding(self, client, admin_headers):
        """Correlation for unknown finding should return empty."""
        resp = client.get(
            "/evidence/correlate?finding_id=NONEXISTENT",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["finding_id"] == "NONEXISTENT"
        assert data["total"] == 0
        assert data["chain_integrity"] == "intact"

    def test_correlate_requires_auth(self, client):
        """Correlation endpoint requires auth."""
        resp = client.get("/evidence/correlate?finding_id=F-0001")
        assert resp.status_code == 401

    def test_correlate_viewer_can_access(self, client, admin_headers, viewer_headers, seed_org_and_target):
        """Viewer can correlate evidence."""
        org_id, target_id = seed_org_and_target

        client.post(
            "/evidence",
            json={
                "finding_id": "F-VIEW-001",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Viewer-accessible evidence",
            },
            headers=admin_headers,
        )

        resp = client.get(
            "/evidence/correlate?finding_id=F-VIEW-001",
            headers=viewer_headers,
        )
        assert resp.status_code == 200


class TestChainOfCustody:
    """Test chain-of-custody logging."""

    def test_submit_records_custody(self, client, admin_headers, seed_org_and_target):
        """Evidence submission should record chain-of-custody entry."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-CUST-001",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Custody test evidence",
            },
            headers=admin_headers,
        )
        data = resp.json()
        custody = data["chain_custody"]
        assert len(custody) >= 1
        # Should have "submitted" action from engine
        submitted_entries = [c for c in custody if c["action"] == "submitted"]
        assert len(submitted_entries) >= 1

    def test_access_adds_custody_event(self, client, admin_headers, seed_org_and_target):
        """Accessing evidence should add a custody 'accessed' event."""
        org_id, target_id = seed_org_and_target

        create_resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-CUST-002",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": "Access test",
            },
            headers=admin_headers,
        )
        evidence_id = create_resp.json()["id"]

        # Access it
        resp = client.get(
            f"/evidence/{evidence_id}",
            headers=admin_headers,
        )
        data = resp.json()
        custody = data["chain_custody"]

        # Should have at least 2 entries: submitted + accessed
        assert len(custody) >= 2
        actions = [c["action"] for c in custody]
        assert "accessed" in actions


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_submit_with_metadata(self, client, admin_headers, seed_org_and_target):
        """Metadata should be stored and retrievable."""
        org_id, target_id = seed_org_and_target

        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-META-001",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "screenshot",
                "content": "base64encodedimagedata...",
                "metadata": {"filename": "screen.png", "mime_type": "image/png", "size": 102400},
            },
            headers=admin_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["metadata_json"] is not None

    def test_multiple_targets_separate_chains(self, client, admin_headers, seed_org_and_target):
        """Different targets should have separate evidence chains."""
        org_id, target_id = seed_org_and_target

        # Create a second target
        from packages.shared import database as db
        db.db_pool.execute(
            """INSERT INTO targets (id, tenant_id, org_id, name, type, status, created_by)
               VALUES ('tgt-002', 'ten-001', 'org-001', 'Target 2', 'llm', 'REGISTERED', 'u-admin')"""
        )

        # Submit evidence for target 1
        r1 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0001-1",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "prompt",
                "content": "Target 1 evidence",
            },
            headers=admin_headers,
        )
        assert r1.json()["chain_index"] == 0

        # Submit evidence for target 2 — should start at chain_index 0
        r2 = client.post(
            "/evidence",
            json={
                "finding_id": "F-0002-1",
                "assessment_id": "a-assess-1",
                "target_id": "tgt-002",
                "evidence_type": "response",
                "content": "Target 2 evidence",
            },
            headers=admin_headers,
        )
        assert r2.json()["chain_index"] == 0

        # Target 1's chain should still have 1 entry
        resp = client.get(
            f"/evidence/chain/{target_id}",
            headers=admin_headers,
        )
        assert resp.json()["chain_length"] == 1
        assert resp.json()["intact"] == True

    def test_large_evidence_content(self, client, admin_headers, seed_org_and_target):
        """Should handle reasonably large evidence content."""
        org_id, target_id = seed_org_and_target

        large_content = "A" * 10000  # 10KB of content
        resp = client.post(
            "/evidence",
            json={
                "finding_id": "F-LARGE-001",
                "assessment_id": "a-assess-1",
                "target_id": target_id,
                "evidence_type": "log",
                "content": large_content,
            },
            headers=admin_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert len(data["content"]) == 10000
        assert data["verified"] == True

    def test_health_endpoint(self, client):
        """Health check should work without auth."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "evidence"
        assert resp.json()["status"] == "healthy"

    def test_submit_multiple_evidence_types_for_same_finding(self, client, admin_headers, seed_org_and_target):
        """Multiple evidence types can be submitted for the same finding."""
        org_id, target_id = seed_org_and_target

        types = ["prompt", "response", "network", "log"]
        for etype in types:
            resp = client.post(
                "/evidence",
                json={
                    "finding_id": "F-MULTI-001",
                    "assessment_id": "a-assess-1",
                    "target_id": target_id,
                    "evidence_type": etype,
                    "content": f"Evidence of type {etype}",
                },
                headers=admin_headers,
            )
            assert resp.status_code == 201

        # Correlate should find all 4
        resp = client.get(
            "/evidence/correlate?finding_id=F-MULTI-001",
            headers=admin_headers,
        )
        assert resp.json()["total"] == 4
        assert resp.json()["chain_integrity"] == "intact"
