"""API Key authentication module.

Handles:
  - API key generation (HMAC-SHA256 based)
  - API key validation via X-API-Key header
  - API key storage and tier management
  - Deprecation header enforcement
"""

import hashlib
import hmac
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, status

from packages.shared import database


# Tier-based rate limits (requests per minute)
TIER_LIMITS = {
    "free": 100,
    "pro": 1000,
    "enterprise": -1,  # unlimited
}


def _hash_key(key: str) -> str:
    """Hash an API key for storage using SHA-256."""
    return hashlib.sha256(key.encode()).hexdigest()


def _generate_api_key() -> tuple[str, str]:
    """Generate a new API key.

    Returns (full_key, key_prefix) where full_key is the raw key
    to give to the user and key_prefix is first 8 chars for display.
    """
    raw = secrets.token_hex(24)  # 48-char hex key
    prefix = raw[:8]
    return f"aisp_{raw}", prefix


def create_api_key(name: str, tier: str, org_id: str, expires_in_days: int) -> dict:
    """Create a new API key in the database.

    Args:
        name: Human-readable name for the key
        tier: Rate limit tier (free/pro/enterprise)
        org_id: Owning organization ID
        expires_in_days: Days until expiration

    Returns:
        dict with api_key info and the raw secret (shown once)
    """
    full_key, prefix = _generate_api_key()
    key_id = str(uuid.uuid4())
    key_hash = _hash_key(full_key)
    now = datetime.now(timezone.utc).isoformat()
    expires_at = (datetime.now(timezone.utc) + timedelta(days=expires_in_days)).isoformat()

    database.db_pool.execute(
        """INSERT INTO api_keys (id, name, key_hash, key_prefix, tier, org_id, expires_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key_id, name, key_hash, prefix, tier, org_id, expires_at),
    )

    created = database.db_pool.fetch_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    return {
        "api_key": created,
        "secret": full_key,
    }


def validate_api_key(request: Request) -> dict:
    """Validate the X-API-Key header and return the API key record.

    Raises HTTPException(401) if no key or invalid.
    Raises HTTPException(410) if key is expired.

    Returns the api_key database row as a dict.
    """
    api_key = request.headers.get("X-API-Key", "")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header. Generate a key at POST /api/v1/auth/token",
        )

    key_hash = _hash_key(api_key)

    row = database.db_pool.fetch_one(
        "SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,)
    )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    if not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has been revoked",
        )

    # Check expiration
    expires_at = row["expires_at"]
    if expires_at:
        try:
            exp_dt = datetime.fromisoformat(expires_at)
            if exp_dt < datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="API key has expired. Generate a new key at POST /api/v1/auth/token",
                )
        except ValueError:
            pass

    # Update last_used_at
    now = datetime.now(timezone.utc).isoformat()
    database.db_pool.execute(
        "UPDATE api_keys SET last_used_at = ? WHERE id = ?",
        (now, row["id"]),
    )

    return dict(row)


def check_api_version(request: Request):
    """Check API versioning headers and enforce deprecation policy.

    Headers:
      - X-API-Version: client can request a specific version
      - X-API-Deprecated: returned by server for deprecated endpoints

    Currently we only support v1, so anything else returns 406.
    """
    api_version = request.headers.get("X-API-Version", "1")
    if api_version != "1":
        raise HTTPException(
            status_code=status.HTTP_406_NOT_ACCEPTABLE,
            detail=f"API version '{api_version}' is not supported. Use X-API-Version: 1",
            headers={"X-API-Version-Supported": "1"},
        )


def list_api_keys(org_id: str) -> list[dict]:
    """List all API keys for an organization."""
    rows = database.db_pool.fetch_all(
        "SELECT id, name, key_prefix, tier, org_id, is_active, created_at, expires_at, last_used_at "
        "FROM api_keys WHERE org_id = ? ORDER BY created_at DESC",
        (org_id,),
    )
    return [dict(r) for r in rows]


def revoke_api_key(key_id: str, org_id: str) -> bool:
    """Revoke an API key."""
    database.db_pool.execute(
        "UPDATE api_keys SET is_active = 0 WHERE id = ? AND org_id = ?",
        (key_id, org_id),
    )
    return True
