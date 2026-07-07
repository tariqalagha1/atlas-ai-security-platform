"""Tests for JWT utilities."""

import sys
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import time

import jwt
import pytest

from packages.shared.jwt_utils import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_token_expiry,
)


class TestJWTUtilities:
    """Test JWT token generation and validation."""

    def test_create_access_token_contains_claims(self):
        """Access token should contain expected claims."""
        token = create_access_token("user-123", "test@example.com", role="admin")
        decoded = decode_token(token)

        assert decoded["sub"] == "user-123"
        assert decoded["email"] == "test@example.com"
        assert decoded["role"] == "admin"
        assert decoded["type"] == "access"
        assert "iat" in decoded
        assert "exp" in decoded
        assert "jti" in decoded

    def test_access_token_expiry(self):
        """Access token should have correct expiry."""
        from datetime import timedelta

        token = create_access_token(
            "user-1", "a@b.com", expires_delta=timedelta(minutes=5)
        )
        decoded = decode_token(token)
        # Expiry should be approximately 5 minutes from now
        assert decoded["exp"] - decoded["iat"] <= 310  # Allow some slack

    def test_create_refresh_token(self):
        """Refresh token should have correct type and longer expiry."""
        token = create_refresh_token("user-456")
        decoded = decode_token(token)

        assert decoded["sub"] == "user-456"
        assert decoded["type"] == "refresh"
        assert "email" not in decoded  # Refresh tokens don't carry email
        assert "role" not in decoded  # Refresh tokens don't carry role
        # Refresh token should expire after access token
        access_expiry = decoded["iat"] + (30 * 60)  # 30 min default
        assert decoded["exp"] > access_expiry

    def test_decode_invalid_token_raises(self):
        """Decoding an invalid token should raise an error."""
        with pytest.raises(Exception):
            decode_token("not.a.valid.token")

    def test_decode_expired_token_raises(self):
        """Decoding an expired token should raise an error."""
        from datetime import timedelta

        # Create a token that expired 1 second ago
        token = create_access_token(
            "user-1", "a@b.com", expires_delta=timedelta(seconds=-1)
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_token(token)

    def test_get_token_expiry_access(self):
        """get_token_expiry for access type returns future datetime."""
        expiry = get_token_expiry("access")
        from datetime import datetime, timezone

        assert expiry > datetime.now(timezone.utc)

    def test_token_uniqueness(self):
        """Each token should have a unique JTI."""
        t1 = create_access_token("user-1", "a@b.com")
        t2 = create_access_token("user-1", "a@b.com")
        d1 = decode_token(t1)
        d2 = decode_token(t2)
        assert d1["jti"] != d2["jti"]
