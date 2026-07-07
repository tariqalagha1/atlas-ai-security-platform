"""Tests for shared database pool."""

import sys
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import pytest

from packages.shared.database import DatabasePool


class TestDatabasePool:
    """Test the DatabasePool class."""

    @pytest.fixture
    def pool(self):
        """Create a fresh in-memory database pool."""
        p = DatabasePool(":memory:")
        p.init_schema()
        return p

    def test_init_schema_creates_tables(self, pool):
        """Schema init should create all expected tables."""
        tables = pool.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        table_names = {t["name"] for t in tables}
        assert "users" in table_names
        assert "organizations" in table_names
        assert "org_members" in table_names
        assert "refresh_tokens" in table_names

    def test_insert_and_fetch(self, pool):
        """Insert a row and fetch it back."""
        pool.execute(
            "INSERT INTO users (id, email, password_hash, name) VALUES (?, ?, ?, ?)",
            ("u1", "test@test.com", "hash123", "Test"),
        )
        user = pool.fetch_one("SELECT * FROM users WHERE id = ?", ("u1",))
        assert user is not None
        assert user["email"] == "test@test.com"
        assert user["name"] == "Test"

    def test_fetch_one_returns_none_for_missing(self, pool):
        """fetch_one should return None when no row matches."""
        result = pool.fetch_one("SELECT * FROM users WHERE id = ?", ("nope",))
        assert result is None

    def test_fetch_all_returns_empty_list(self, pool):
        """fetch_all should return empty list when no rows match."""
        result = pool.fetch_all("SELECT * FROM users WHERE id = ?", ("nope",))
        assert result == []
