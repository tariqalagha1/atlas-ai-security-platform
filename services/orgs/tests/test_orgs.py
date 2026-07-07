"""Tests for Organization Service — CI-0001.

Covers:
  - Organization CRUD (create, read, update, delete)
  - Business rules (name uniqueness, slug uniqueness, at-least-1-admin)
  - Tenant CRUD within orgs
  - AI Inventory (Target) CRUD within tenants
  - Target search, filtering, pagination
  - Target lifecycle transitions (REGISTERED → ACTIVE → ARCHIVED)
  - RBAC enforcement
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
    """Initialize a fresh DB for every test."""
    import packages.shared.database as db_mod

    db_path = Path(tempfile.gettempdir()) / "atlas_test_orgs.db"
    db_mod.db_pool = DatabasePool(str(db_path))
    db_mod.db_pool.init_schema()
    # Clear all data
    for table in ["targets", "tenants", "org_members", "organizations", "refresh_tokens", "users"]:
        try:
            db_mod.db_pool.execute(f"DELETE FROM {table}")
        except Exception:
            pass
    yield
    for table in ["targets", "tenants", "org_members", "organizations", "refresh_tokens", "users"]:
        try:
            db_mod.db_pool.execute(f"DELETE FROM {table}")
        except Exception:
            pass


@pytest.fixture
def client():
    """Create a TestClient for the orgs service."""
    from orgs.main import app

    return TestClient(app)


@pytest.fixture
def admin_user_id():
    """Create an admin user and return their ID."""
    import uuid
    import packages.shared.database as db_mod

    uid = str(uuid.uuid4())
    db_mod.db_pool.execute(
        "INSERT INTO users (id, email, password_hash, name, role) VALUES (?, ?, ?, ?, ?)",
        (uid, "admin@test.com", "$2b$12$hash", "Admin User", "admin"),
    )
    return uid


@pytest.fixture
def normal_user_id():
    """Create a normal user and return their ID."""
    import uuid
    import packages.shared.database as db_mod

    uid = str(uuid.uuid4())
    db_mod.db_pool.execute(
        "INSERT INTO users (id, email, password_hash, name, role) VALUES (?, ?, ?, ?, ?)",
        (uid, "user@test.com", "$2b$12$hash", "Normal User", "user"),
    )
    return uid


def _auth_headers(user_id: str, role: str = "admin", email: str = "test@test.com") -> dict:
    """Generate authorization headers with a valid JWT."""
    token = create_access_token(user_id=user_id, email=email, role=role)
    return {"Authorization": f"Bearer {token}"}


def _create_org(client, user_id: str, name: str = "Test Org", slug: str = "test-org") -> dict:
    """Helper: create an org and return the response JSON."""
    resp = client.post(
        "/orgs",
        json={"name": name, "slug": slug},
        headers=_auth_headers(user_id),
    )
    assert resp.status_code == 201, f"Failed to create org: {resp.text}"
    return resp.json()


def _create_tenant(client, org_id: str, user_id: str, name: str = "Test Tenant", slug: str = "test-tenant") -> dict:
    """Helper: create a tenant and return the response JSON."""
    resp = client.post(
        f"/orgs/{org_id}/tenants",
        json={"name": name, "slug": slug, "api_key_namespace": "test-ns"},
        headers=_auth_headers(user_id),
    )
    assert resp.status_code == 201, f"Failed to create tenant: {resp.text}"
    return resp.json()


def _create_target(
    client,
    org_id: str,
    tenant_id: str,
    user_id: str,
    name: str = "GPT-4 API",
    target_type: str = "llm",
    **kwargs,
) -> dict:
    """Helper: create a target and return the response JSON."""
    payload = {
        "name": name,
        "type": target_type,
        "provider": kwargs.get("provider", "openai"),
        "endpoint_url": kwargs.get("endpoint_url", "https://api.openai.com/v1"),
        "capabilities": kwargs.get("capabilities", ["text-generation", "chat"]),
        "description": kwargs.get("description", "Test AI system"),
        "tags": kwargs.get("tags", ["production", "llm"]),
    }
    resp = client.post(
        f"/orgs/{org_id}/tenants/{tenant_id}/targets",
        json=payload,
        headers=_auth_headers(user_id),
    )
    assert resp.status_code == 201, f"Failed to create target: {resp.text}"
    return resp.json()


# ── Health Check ──────────────────────────────────────────────────


class TestHealth:
    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"
        assert resp.json()["service"] == "orgs"


# ── Organization CRUD ─────────────────────────────────────────────


class TestOrgCreate:
    def test_create_org_success(self, client, admin_user_id):
        resp = client.post(
            "/orgs",
            json={"name": "My Org", "slug": "my-org"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Org"
        assert data["slug"] == "my-org"
        assert data["owner_id"] == admin_user_id
        assert data["is_active"] is True

    def test_create_org_duplicate_name(self, client, admin_user_id):
        _create_org(client, admin_user_id, name="Unique Org", slug="unique-1")
        resp = client.post(
            "/orgs",
            json={"name": "Unique Org", "slug": "unique-2"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_create_org_duplicate_slug(self, client, admin_user_id):
        _create_org(client, admin_user_id, name="Org A", slug="same-slug")
        resp = client.post(
            "/orgs",
            json={"name": "Org B", "slug": "same-slug"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_create_org_without_auth(self, client):
        resp = client.post("/orgs", json={"name": "No Auth", "slug": "no-auth"})
        assert resp.status_code == 401

    def test_create_org_normal_user_can_create(self, client, normal_user_id):
        resp = client.post(
            "/orgs",
            json={"name": "User Org", "slug": "user-org"},
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 201


class TestOrgGet:
    def test_get_org(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.get(
            f"/orgs/{org['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Test Org"
        assert len(data["members"]) >= 1

    def test_get_org_not_found(self, client, admin_user_id):
        resp = client.get(
            "/orgs/nonexistent-id",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404


class TestOrgUpdate:
    def test_update_org_name(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.put(
            f"/orgs/{org['id']}",
            json={"name": "Renamed Org"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Renamed Org"

    def test_update_org_slug(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.put(
            f"/orgs/{org['id']}",
            json={"slug": "renamed-org"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["slug"] == "renamed-org"

    def test_update_org_duplicate_name(self, client, admin_user_id):
        _create_org(client, admin_user_id, name="Existing Org", slug="existing-org")
        org2 = _create_org(client, admin_user_id, name="Second Org", slug="second-org")
        resp = client.put(
            f"/orgs/{org2['id']}",
            json={"name": "Existing Org"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_update_org_no_fields(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.put(
            f"/orgs/{org['id']}",
            json={},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 400

    def test_update_org_non_admin_forbidden(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="Admin Org", slug="admin-org")
        # Normal user not a member — should fail
        resp = client.put(
            f"/orgs/{org['id']}",
            json={"name": "Hijacked"},
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403


class TestOrgDelete:
    def test_delete_org_owner(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.delete(
            f"/orgs/{org['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 204

    def test_delete_org_not_found(self, client, admin_user_id):
        resp = client.delete(
            "/orgs/nonexistent",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404

    def test_delete_org_non_owner(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="Protected", slug="protected")
        resp = client.delete(
            f"/orgs/{org['id']}",
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403


class TestOrgList:
    def test_list_orgs(self, client, admin_user_id):
        _create_org(client, admin_user_id, name="Org 1", slug="org-1")
        _create_org(client, admin_user_id, name="Org 2", slug="org-2")
        resp = client.get("/orgs", headers=_auth_headers(admin_user_id))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2


# ── Member Management ─────────────────────────────────────────────


class TestMemberRemove:
    def test_remove_member(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="Member Org", slug="member-org")
        # Add normal user as member
        client.post(
            f"/orgs/{org['id']}/members",
            json={"user_id": normal_user_id, "role": "member"},
            headers=_auth_headers(admin_user_id),
        )
        # Remove them
        resp = client.delete(
            f"/orgs/{org['id']}/members/{normal_user_id}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 204

    def test_remove_last_admin_fails(self, client, admin_user_id, normal_user_id):
        import uuid
        import packages.shared.database as db_mod

        org = _create_org(client, admin_user_id, name="Solo Admin Org", slug="solo-admin")
        # The creator (admin_user_id) is the only owner — remove should fail
        resp = client.delete(
            f"/orgs/{org['id']}/members/{admin_user_id}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_remove_nonexistent_member(self, client, admin_user_id):
        import uuid

        org = _create_org(client, admin_user_id, name="No Member", slug="no-member")
        resp = client.delete(
            f"/orgs/{org['id']}/members/{str(uuid.uuid4())}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404


# ── Tenant CRUD ───────────────────────────────────────────────────


class TestTenantCreate:
    def test_create_tenant(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.post(
            f"/orgs/{org['id']}/tenants",
            json={"name": "Dev Tenant", "slug": "dev", "api_key_namespace": "dev-keys"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Dev Tenant"
        assert data["slug"] == "dev"
        assert data["api_key_namespace"] == "dev-keys"
        assert data["org_id"] == org["id"]

    def test_create_tenant_duplicate_slug_in_org(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        _create_tenant(client, org["id"], admin_user_id, name="Tenant A", slug="shared")
        resp = client.post(
            f"/orgs/{org['id']}/tenants",
            json={"name": "Tenant B", "slug": "shared"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_create_tenant_same_slug_different_org(self, client, admin_user_id):
        org1 = _create_org(client, admin_user_id, name="Org 1", slug="org-1")
        org2 = _create_org(client, admin_user_id, name="Org 2", slug="org-2")
        _create_tenant(client, org1["id"], admin_user_id, name="T1", slug="shared")
        # Same slug in different org should be OK
        resp = client.post(
            f"/orgs/{org2['id']}/tenants",
            json={"name": "T2", "slug": "shared"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 201

    def test_create_tenant_non_member_forbidden(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="Private Org", slug="private")
        resp = client.post(
            f"/orgs/{org['id']}/tenants",
            json={"name": "Bad Tenant", "slug": "bad"},
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403


class TestTenantGet:
    def test_get_tenant(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Test Tenant"

    def test_get_tenant_not_found(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        resp = client.get(
            f"/orgs/{org['id']}/tenants/nonexistent",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404


class TestTenantList:
    def test_list_tenants(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        _create_tenant(client, org["id"], admin_user_id, name="T1", slug="t1")
        _create_tenant(client, org["id"], admin_user_id, name="T2", slug="t2")
        resp = client.get(
            f"/orgs/{org['id']}/tenants",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 2


class TestTenantUpdate:
    def test_update_tenant_name(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}",
            json={"name": "Renamed Tenant"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Renamed Tenant"

    def test_update_tenant_deactivate(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}",
            json={"is_active": False},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["is_active"] is False


class TestTenantDelete:
    def test_delete_tenant(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.delete(
            f"/orgs/{org['id']}/tenants/{tenant['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 204

    def test_delete_tenant_cascades_targets(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(client, org["id"], tenant["id"], admin_user_id)

        client.delete(
            f"/orgs/{org['id']}/tenants/{tenant['id']}",
            headers=_auth_headers(admin_user_id),
        )
        # Verify targets are also gone
        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404  # Tenant no longer exists


# ── AI Inventory (Target) CRUD ────────────────────────────────────


class TestTargetCreate:
    def test_create_target(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.post(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets",
            json={
                "name": "GPT-4",
                "type": "llm",
                "provider": "openai",
                "endpoint_url": "https://api.openai.com/v1",
                "capabilities": ["text-generation", "chat"],
                "description": "GPT-4 API endpoint",
                "tags": ["production", "llm"],
            },
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "GPT-4"
        assert data["type"] == "llm"
        assert data["classification"] == "GENERATIVE_AI"
        assert data["status"] == "REGISTERED"
        assert data["created_by"] == admin_user_id

    def test_create_target_classification(self, client, admin_user_id):
        """Test auto-classification of different AI types."""
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)

        cases = [
            ("llm", "GENERATIVE_AI"),
            ("chatbot", "GENERATIVE_AI"),
            ("text-generation", "GENERATIVE_AI"),
            ("image-generation", "GENERATIVE_AI"),
            ("speech-to-text", "SPEECH_AI"),
            ("sentiment-analysis", "NLP"),
            ("object-detection", "COMPUTER_VISION"),
            ("anomaly-detection", "ANALYTICS_AI"),
            ("embeddings", "DATA_AI"),
            ("unknown-type", "OTHER"),
        ]
        for ai_type, expected_class in cases:
            resp = client.post(
                f"/orgs/{org['id']}/tenants/{tenant['id']}/targets",
                json={"name": f"Test {ai_type}", "type": ai_type, "provider": "test"},
                headers=_auth_headers(admin_user_id),
            )
            assert resp.status_code == 201, f"Failed for type {ai_type}"
            assert resp.json()["classification"] == expected_class, f"Wrong classification for {ai_type}"


class TestTargetGet:
    def test_get_target(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "GPT-4 API"

    def test_get_target_not_found(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/nonexistent",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 404


class TestTargetUpdate:
    def test_update_target_name(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            json={"name": "GPT-4 Turbo"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "GPT-4 Turbo"

    def test_update_target_type_reclassifies(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id, target_type="llm")
        assert target["classification"] == "GENERATIVE_AI"

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            json={"type": "object-detection"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["classification"] == "COMPUTER_VISION"

    def test_update_target_no_fields(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            json={},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 400


class TestTargetDelete:
    def test_delete_target(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.delete(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 204

    def test_delete_target_non_admin_forbidden(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="Shared", slug="shared")
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.delete(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}",
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403


# ── Target Search & Filter ────────────────────────────────────────


class TestTargetSearch:
    def test_search_by_name(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="Alpha AI")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="Beta ML")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="Gamma DL")

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?search=Alpha",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["targets"][0]["name"] == "Alpha AI"

    def test_search_by_description(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(
            client, org["id"], tenant["id"], admin_user_id,
            name="System A", description="Anomaly detection pipeline",
        )
        _create_target(
            client, org["id"], tenant["id"], admin_user_id,
            name="System B", description="Standard chat bot",
        )

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?search=anomaly",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_search_no_results(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?search=zzznotfound",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


class TestTargetFilter:
    def test_filter_by_type(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="LLM Target", target_type="llm")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="OCR Target", target_type="ocr")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="LLM 2", target_type="llm")

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?type=llm",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    def test_filter_by_status(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        t1 = _create_target(client, org["id"], tenant["id"], admin_user_id, name="Registered")
        t2 = _create_target(client, org["id"], tenant["id"], admin_user_id, name="Active")
        # Activate the second one
        client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{t2['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?status=ACTIVE",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_filter_by_tag(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="Prod AI", tags=["production", "critical"])
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="Dev AI", tags=["development", "llm"])

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?tag=production",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1


class TestTargetPagination:
    def test_pagination(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        for i in range(5):
            _create_target(client, org["id"], tenant["id"], admin_user_id, name=f"Target {i}")

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?page=1&page_size=2",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["targets"]) == 2
        assert data["page"] == 1
        assert data["page_size"] == 2

        # Page 3 should have exactly 1
        resp2 = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets?page=3&page_size=2",
            headers=_auth_headers(admin_user_id),
        )
        assert resp2.status_code == 200
        assert len(resp2.json()["targets"]) == 1


class TestTargetList:
    def test_list_all_targets(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="T1")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="T2")
        _create_target(client, org["id"], tenant["id"], admin_user_id, name="T3")

        resp = client.get(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 3


# ── Target Lifecycle ──────────────────────────────────────────────


class TestTargetLifecycle:
    def test_activate_target(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)
        assert target["status"] == "REGISTERED"

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ACTIVE"

    def test_archive_from_active(self, client, admin_user_id):
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        # REGISTERED → ACTIVE
        client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )
        # ACTIVE → ARCHIVED
        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ARCHIVED"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ARCHIVED"

    def test_archive_from_registered(self, client, admin_user_id):
        """Can archive directly from REGISTERED (skip ACTIVE)."""
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ARCHIVED"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ARCHIVED"

    def test_reactivate_archived_fails(self, client, admin_user_id):
        """ARCHIVED is terminal; cannot go back to ACTIVE."""
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        # Archive it
        client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ARCHIVED"},
            headers=_auth_headers(admin_user_id),
        )
        # Try to reactivate
        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_activate_already_active_noop(self, client, admin_user_id):
        """Transitioning ACTIVE → ACTIVE should fail (no self-transition)."""
        org = _create_org(client, admin_user_id)
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        # Activate
        client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )
        # Try to activate again
        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 409

    def test_lifecycle_non_admin_forbidden(self, client, admin_user_id, normal_user_id):
        org = _create_org(client, admin_user_id, name="LC Org", slug="lc-org")
        tenant = _create_tenant(client, org["id"], admin_user_id)
        target = _create_target(client, org["id"], tenant["id"], admin_user_id)

        resp = client.put(
            f"/orgs/{org['id']}/tenants/{tenant['id']}/targets/{target['id']}/status",
            json={"status": "ACTIVE"},
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403


# ── RBAC / Access Control ─────────────────────────────────────────


class TestRBAC:
    def test_platform_admin_can_access_any_org(self, client, admin_user_id, normal_user_id):
        """Platform admin should be able to access orgs they're not a member of."""
        org = _create_org(client, normal_user_id, name="User Org", slug="user-org")
        resp = client.get(
            f"/orgs/{org['id']}",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.status_code == 200

    def test_normal_user_cannot_access_other_org(self, client, admin_user_id, normal_user_id):
        """Normal user should not access orgs they're not a member of."""
        org = _create_org(client, admin_user_id, name="Admin Private", slug="admin-private")
        resp = client.get(
            f"/orgs/{org['id']}",
            headers=_auth_headers(normal_user_id, role="user", email="user@test.com"),
        )
        assert resp.status_code == 403

    def test_unauthorized_no_token(self, client):
        resp = client.get("/orgs")
        assert resp.status_code == 401


# ── Schema Helper Functions ───────────────────────────────────────


class TestSchemaHelpers:
    def test_classify_target_type(self):
        from orgs.schemas import classify_target_type

        assert classify_target_type("llm") == "GENERATIVE_AI"
        assert classify_target_type("unknown-xyz") == "OTHER"
        assert classify_target_type("") == "OTHER"

    def test_serialize_deserialize_list(self):
        from orgs.schemas import serialize_list, deserialize_list

        original = ["a", "b", "c"]
        serialized = serialize_list(original)
        assert deserialize_list(serialized) == original
        assert deserialize_list(None) == []
        assert deserialize_list("invalid-json") == []

    def test_is_valid_transition(self):
        from orgs.schemas import is_valid_transition, allowed_transitions

        assert is_valid_transition("REGISTERED", "ACTIVE") is True
        assert is_valid_transition("REGISTERED", "ARCHIVED") is True
        assert is_valid_transition("ACTIVE", "ARCHIVED") is True
        assert is_valid_transition("ACTIVE", "REGISTERED") is False
        assert is_valid_transition("ARCHIVED", "ACTIVE") is False
        assert is_valid_transition("ARCHIVED", "REGISTERED") is False
        assert is_valid_transition("REGISTERED", "REGISTERED") is False

        assert allowed_transitions("REGISTERED") == ["ACTIVE", "ARCHIVED"]
        assert allowed_transitions("ACTIVE") == ["ARCHIVED"]
        assert allowed_transitions("ARCHIVED") == []

    def test_tenant_isolation(self, client, admin_user_id):
        """Targets in one tenant should not be visible from another tenant."""
        org = _create_org(client, admin_user_id)
        t1 = _create_tenant(client, org["id"], admin_user_id, name="Tenant 1", slug="tenant-1")
        t2 = _create_tenant(client, org["id"], admin_user_id, name="Tenant 2", slug="tenant-2")

        _create_target(client, org["id"], t1["id"], admin_user_id, name="T1 Target")
        _create_target(client, org["id"], t2["id"], admin_user_id, name="T2 Target")

        # Query tenant 1 — should only see its own target
        resp = client.get(
            f"/orgs/{org['id']}/tenants/{t1['id']}/targets",
            headers=_auth_headers(admin_user_id),
        )
        assert resp.json()["total"] == 1
        assert resp.json()["targets"][0]["name"] == "T1 Target"
