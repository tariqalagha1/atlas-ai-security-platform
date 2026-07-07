"""Auth Service route handlers."""

import hashlib
import uuid
from datetime import datetime, timezone

import bcrypt
from fastapi import APIRouter, HTTPException, status

from packages.shared.config import config
from packages.shared import database
from packages.shared.jwt_utils import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_token_expiry,
)
from packages.shared.audit import audit_logger

from .schemas import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_token(token: str) -> str:
    """Hash a token for storage (SHA-256)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest):
    """Register a new user account."""
    # Check if user already exists
    existing = database.db_pool.fetch_one(
        "SELECT id FROM users WHERE email = ?", (body.email,)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    # Create user
    user_id = str(uuid.uuid4())
    password_hash = hash_password(body.password)

    database.db_pool.execute(
        """INSERT INTO users (id, email, password_hash, name, role)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, body.email, password_hash, body.name, "user"),
    )

    # Generate tokens
    access_token = create_access_token(user_id, body.email, role="user")
    refresh_token = create_refresh_token(user_id)

    # Store refresh token
    token_id = str(uuid.uuid4())
    expires_at = get_token_expiry("refresh").strftime("%Y-%m-%d %H:%M:%S")
    database.db_pool.execute(
        """INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at)
           VALUES (?, ?, ?, ?)""",
        (token_id, user_id, hash_token(refresh_token), expires_at),
    )

    # Audit: user registered
    audit_logger.log(
        action="register",
        user_id=user_id,
        user_email=body.email,
        resource_type="user",
        resource_id=user_id,
        new_value={"name": body.name, "role": "user"},
    )

    return RegisterResponse(
        user=UserResponse(id=user_id, email=body.email, name=body.name, role="user"),
        tokens=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        ),
    )


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest):
    """Authenticate a user and return tokens."""
    user = database.db_pool.fetch_one(
        "SELECT id, email, password_hash, name, role, is_active FROM users WHERE email = ?",
        (body.email,),
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Generate tokens
    access_token = create_access_token(user["id"], user["email"], role=user["role"])
    refresh_token = create_refresh_token(user["id"])

    # Store refresh token
    token_id = str(uuid.uuid4())
    expires_at = get_token_expiry("refresh").strftime("%Y-%m-%d %H:%M:%S")
    database.db_pool.execute(
        """INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at)
           VALUES (?, ?, ?, ?)""",
        (token_id, user["id"], hash_token(refresh_token), expires_at),
    )

    # Audit: user logged in
    audit_logger.log(
        action="login",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="session",
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest):
    """Refresh an access token using a valid refresh token."""
    try:
        payload = decode_token(body.refresh_token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )

    user_id = payload["sub"]

    # Verify refresh token exists in DB
    token_hash = hash_token(body.refresh_token)
    stored = database.db_pool.fetch_one(
        "SELECT id FROM refresh_tokens WHERE token_hash = ? AND user_id = ?",
        (token_hash, user_id),
    )
    if not stored:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked",
        )

    # Get user info
    user = database.db_pool.fetch_one(
        "SELECT email, role FROM users WHERE id = ? AND is_active = 1",
        (user_id,),
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )

    # Delete old refresh token (rotation)
    database.db_pool.execute("DELETE FROM refresh_tokens WHERE token_hash = ?", (token_hash,))

    # Issue new tokens
    access_token = create_access_token(user_id, user["email"], role=user["role"])
    new_refresh_token = create_refresh_token(user_id)

    # Store new refresh token
    new_token_id = str(uuid.uuid4())
    expires_at = get_token_expiry("refresh").strftime("%Y-%m-%d %H:%M:%S")
    database.db_pool.execute(
        """INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at)
           VALUES (?, ?, ?, ?)""",
        (new_token_id, user_id, hash_token(new_refresh_token), expires_at),
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=config.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: LogoutRequest):
    """Logout — revoke the current refresh token."""
    try:
        payload = decode_token(body.access_token)
    except Exception:
        # Even if token is invalid, logout is still "successful"
        return

    user_id = payload["sub"]

    # Revoke all refresh tokens for the user (full logout)
    database.db_pool.execute(
        "DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,)
    )

    # Audit: user logged out
    audit_logger.log(
        action="logout",
        user_id=user_id,
        resource_type="session",
    )
