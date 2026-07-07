"""Tests for Auth Service endpoints."""

import sys
import tempfile
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import pytest
from fastapi.testclient import TestClient

from packages.shared.database import DatabasePool


@pytest.fixture(autouse=True)
def setup_db():
    """Ensure schema is initialized on a shared file-based DB before each test."""
    import packages.shared.database as db_mod
    # Use a temp file DB so all threads share the same database
    db_path = Path(tempfile.gettempdir()) / "atlas_test.db"
    db_mod.db_pool = DatabasePool(str(db_path))
    db_mod.db_pool.init_schema()
    # Clear data between tests
    db_mod.db_pool.execute("DELETE FROM refresh_tokens")
    db_mod.db_pool.execute("DELETE FROM org_members")
    db_mod.db_pool.execute("DELETE FROM organizations")
    db_mod.db_pool.execute("DELETE FROM users")
    yield
    # Cleanup
    db_mod.db_pool.execute("DELETE FROM refresh_tokens")
    db_mod.db_pool.execute("DELETE FROM org_members")
    db_mod.db_pool.execute("DELETE FROM organizations")
    db_mod.db_pool.execute("DELETE FROM users")


@pytest.fixture
def client():
    """Create a TestClient for the auth service."""
    from auth.main import app
    return TestClient(app)


class TestHealthEndpoint:
    """Test health check endpoint."""

    def test_health_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["service"] == "auth"


class TestRegister:
    """Test user registration."""

    def test_register_success(self, client):
        resp = client.post("/auth/register", json={
            "email": "newuser@example.com",
            "password": "securePass123!",
            "name": "New User",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["user"]["email"] == "newuser@example.com"
        assert data["user"]["name"] == "New User"
        assert data["user"]["role"] == "user"
        assert "access_token" in data["tokens"]
        assert "refresh_token" in data["tokens"]
        assert data["tokens"]["token_type"] == "bearer"

    def test_register_duplicate_email(self, client):
        """Registering with an existing email should fail."""
        client.post("/auth/register", json={
            "email": "dupe@example.com",
            "password": "securePass123!",
            "name": "First User",
        })
        resp = client.post("/auth/register", json={
            "email": "dupe@example.com",
            "password": "securePass123!",
            "name": "Second User",
        })
        assert resp.status_code == 409

    def test_register_short_password(self, client):
        """Password shorter than 8 chars should be rejected."""
        resp = client.post("/auth/register", json={
            "email": "short@example.com",
            "password": "short",
            "name": "Short Pass",
        })
        assert resp.status_code == 422

    def test_register_invalid_email(self, client):
        """Invalid email should be rejected."""
        resp = client.post("/auth/register", json={
            "email": "not-an-email",
            "password": "securePass123!",
            "name": "Bad Email",
        })
        assert resp.status_code == 422


class TestLogin:
    """Test user login."""

    REGISTER_PAYLOAD = {
        "email": "login@example.com",
        "password": "securePass123!",
        "name": "Login User",
    }

    @pytest.fixture(autouse=True)
    def setup_user(self, client):
        """Register a user before login tests."""
        client.post("/auth/register", json=self.REGISTER_PAYLOAD)

    def test_login_success(self, client):
        resp = client.post("/auth/login", json={
            "email": "login@example.com",
            "password": "securePass123!",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data

    def test_login_wrong_password(self, client):
        resp = client.post("/auth/login", json={
            "email": "login@example.com",
            "password": "wrongpassword",
        })
        assert resp.status_code == 401

    def test_login_nonexistent_user(self, client):
        resp = client.post("/auth/login", json={
            "email": "nobody@example.com",
            "password": "securePass123!",
        })
        assert resp.status_code == 401


class TestRefresh:
    """Test token refresh."""

    @pytest.fixture
    def tokens(self, client):
        """Register and login to get tokens."""
        client.post("/auth/register", json={
            "email": "refresh@example.com",
            "password": "securePass123!",
            "name": "Refresh User",
        })
        resp = client.post("/auth/login", json={
            "email": "refresh@example.com",
            "password": "securePass123!",
        })
        return resp.json()

    def test_refresh_success(self, client, tokens):
        resp = client.post("/auth/refresh", json={
            "refresh_token": tokens["refresh_token"],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data

    def test_refresh_with_access_token_fails(self, client, tokens):
        """Using an access token for refresh should fail."""
        resp = client.post("/auth/refresh", json={
            "refresh_token": tokens["access_token"],
        })
        assert resp.status_code == 401

    def test_refresh_with_invalid_token(self, client):
        resp = client.post("/auth/refresh", json={
            "refresh_token": "invalid.token.here",
        })
        assert resp.status_code == 401

    def test_refresh_token_rotation(self, client, tokens):
        """After refresh, old refresh token should be invalid."""
        old_refresh = tokens["refresh_token"]
        resp = client.post("/auth/refresh", json={
            "refresh_token": old_refresh,
        })
        assert resp.status_code == 200

        # Try to use the old refresh token again — should fail
        resp2 = client.post("/auth/refresh", json={
            "refresh_token": old_refresh,
        })
        assert resp2.status_code == 401


class TestLogout:
    """Test logout."""

    @pytest.fixture
    def tokens(self, client):
        """Register and login to get tokens."""
        client.post("/auth/register", json={
            "email": "logout@example.com",
            "password": "securePass123!",
            "name": "Logout User",
        })
        resp = client.post("/auth/login", json={
            "email": "logout@example.com",
            "password": "securePass123!",
        })
        return resp.json()

    def test_logout_success(self, client, tokens):
        resp = client.post("/auth/logout", json={
            "access_token": tokens["access_token"],
        })
        assert resp.status_code == 204

    def test_logout_invalidates_refresh(self, client, tokens):
        """After logout, refresh token should no longer work."""
        client.post("/auth/logout", json={
            "access_token": tokens["access_token"],
        })
        resp = client.post("/auth/refresh", json={
            "refresh_token": tokens["refresh_token"],
        })
        assert resp.status_code == 401


class TestPasswordHashing:
    """Test password hashing with bcrypt."""

    def test_hash_and_verify(self):
        from auth.routes import hash_password, verify_password

        pw = "mySecretPass123!"
        hashed = hash_password(pw)
        assert hashed != pw
        assert verify_password(pw, hashed)
        assert not verify_password("wrongpass", hashed)

    def test_same_password_different_hashes(self):
        """Same password should produce different hashes (salting)."""
        from auth.routes import hash_password

        pw = "samePass"
        h1 = hash_password(pw)
        h2 = hash_password(pw)
        assert h1 != h2
