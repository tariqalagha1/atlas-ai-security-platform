"""JWT utilities for token generation and validation."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt

from .config import config


def create_access_token(
    user_id: str,
    email: str,
    role: str = "user",
    expires_delta: timedelta | None = None,
) -> str:
    """Create a JWT access token."""
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        or timedelta(minutes=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "iat": now,
        "exp": expire,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    """Create a JWT refresh token."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=config.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "type": "refresh",
        "iat": now,
        "exp": expire,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token. Raises on invalid/expired token.

    Supports key rotation: tries the current JWT_SECRET first, then falls
    back to JWT_PREVIOUS_SECRETS so tokens issued before a key rotation
    remain valid during the rotation window.
    """
    secrets_to_try = [config.JWT_SECRET] + config.JWT_PREVIOUS_SECRETS
    last_error = None

    for secret in secrets_to_try:
        try:
            return jwt.decode(
                token, secret, algorithms=[config.JWT_ALGORITHM]
            )
        except jwt.ExpiredSignatureError:
            # Expired tokens should never be accepted, even with old keys
            raise
        except jwt.InvalidSignatureError as e:
            last_error = e
            continue  # Try next secret
        except Exception as e:
            last_error = e
            continue  # Try next secret (e.g. malformed token)

    # All secrets exhausted — raise the last error (or a generic one)
    if last_error is not None:
        raise last_error
    raise jwt.InvalidTokenError("Token could not be validated")


def get_token_expiry(token_type: str = "access") -> datetime:
    """Get the expiry datetime for a token type."""
    now = datetime.now(timezone.utc)
    if token_type == "access":
        return now + timedelta(minutes=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    return now + timedelta(days=config.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
