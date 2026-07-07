"""User Service route handlers with RBAC middleware."""

import uuid
from functools import wraps
from typing import Callable

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request, status

from packages.shared.config import config
from packages.shared import database
from packages.shared.jwt_utils import decode_token

from .schemas import (
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])


# ── RBAC Middleware ──────────────────────────────────────────────


def require_auth(
    roles: list[str] | None = None,
    allow_self: bool = False,
    user_id_param: str = "user_id",
) -> Callable:
    """Dependency factory that validates JWT and optional RBAC roles.

    Args:
        roles: List of allowed roles (e.g., ['admin']). None means any authenticated user.
        allow_self: If True, the user can access their own resource regardless of role.
        user_id_param: Name of the path parameter containing the target user ID.
    """

    def _require_auth_dep(request: Request):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid Authorization header",
            )

        token = auth_header[7:]
        try:
            payload = decode_token(token)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )

        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )

        # Fetch fresh user data from DB
        user = database.db_pool.fetch_one(
            "SELECT id, email, name, role, is_active FROM users WHERE id = ?",
            (payload["sub"],),
        )
        if not user or not user["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or deactivated",
            )

        # RBAC check
        if roles is not None:
            target_user_id = request.path_params.get(user_id_param)
            is_self = allow_self and target_user_id == user["id"]
            if user["role"] not in roles and not is_self:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions",
                )

        return user

    return _require_auth_dep


# ── Helpers ──────────────────────────────────────────────────────


def _user_to_response(row: dict) -> UserResponse:
    return UserResponse(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        role=row["role"],
        org_id=row.get("org_id"),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# ── Routes ───────────────────────────────────────────────────────


@router.get("", response_model=UserListResponse)
async def list_users(user: dict = Depends(require_auth(roles=["admin"]))):
    """List all users (admin only)."""
    rows = database.db_pool.fetch_all("SELECT * FROM users ORDER BY created_at DESC")
    return UserListResponse(
        users=[_user_to_response(r) for r in rows],
        total=len(rows),
    )


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, user: dict = Depends(require_auth(roles=["admin"]))):
    """Create a new user (admin only)."""
    existing = database.db_pool.fetch_one(
        "SELECT id FROM users WHERE email = ?", (body.email,)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    user_id = str(uuid.uuid4())
    password_hash_bcrypt = hash_password(body.password)

    database.db_pool.execute(
        """INSERT INTO users (id, email, password_hash, name, role, org_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (user_id, body.email, password_hash_bcrypt, body.name, body.role, body.org_id),
    )

    created = database.db_pool.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return _user_to_response(created)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    user: dict = Depends(require_auth(allow_self=True, user_id_param="user_id")),
):
    """Get a user by ID. Authenticated users can view themselves; admins can view any."""
    target = database.db_pool.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _user_to_response(target)


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    body: UserUpdate,
    user: dict = Depends(require_auth(allow_self=True, user_id_param="user_id")),
):
    """Update a user. Users can update themselves; admins can update any user."""
    target = database.db_pool.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Non-admins cannot change role
    if user["role"] != "admin" and body.role is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can change roles",
        )

    updates = {}
    if body.name is not None:
        updates["name"] = body.name
    if body.role is not None:
        updates["role"] = body.role
    if body.org_id is not None:
        updates["org_id"] = body.org_id
    if body.is_active is not None:
        updates["is_active"] = int(body.is_active)

    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [user_id]
        database.db_pool.execute(
            f"UPDATE users SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
            tuple(values),
        )

    updated = database.db_pool.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return _user_to_response(updated)
