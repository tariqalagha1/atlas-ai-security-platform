"""RBAC (Role-Based Access Control) middleware and utilities.

Provides centralized role/permission checking for the AISP platform.
Roles: admin, developer, viewer, auditor

Role Matrix:
  - admin:     Full CRUD on all resources
  - developer: Full CRUD on all resources
  - viewer:    Read-only on all resources
  - auditor:   Read-only on all resources (same as viewer)
"""

from typing import Callable

from fastapi import HTTPException, Request, status

from .jwt_utils import decode_token
from . import database

# ── Role Constants ─────────────────────────────────────────────────

ADMIN_ROLES = {"admin", "developer"}       # Can CRUD
READONLY_ROLES = {"viewer", "auditor"}     # Read-only
ALL_ROLES = ADMIN_ROLES | READONLY_ROLES   # All valid roles

# Mapping: HTTP method → permission needed
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def has_write_access(role: str) -> bool:
    """Check if a role has write/CREATE/UPDATE/DELETE access."""
    return role in ADMIN_ROLES


def has_read_access(role: str) -> bool:
    """Check if a role has read access (all roles do)."""
    return role in ALL_ROLES


def get_user_from_request(request: Request) -> dict:
    """Extract and validate the authenticated user from request headers.

    Returns the user dict from the database.
    Raises HTTPException 401 or 403 on failure.
    """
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

    user = database.db_pool.fetch_one(
        "SELECT id, email, name, role, is_active FROM users WHERE id = ?",
        (payload["sub"],),
    )
    if not user or not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )

    return user


def require_auth(
    roles: list[str] | None = None,
    allow_self: bool = False,
    user_id_param: str = "user_id",
) -> Callable:
    """Dependency factory for FastAPI routes.

    Args:
        roles: List of allowed roles. None means any authenticated user.
        allow_self: If True, users can access their own resources.
        user_id_param: Path parameter containing the target user ID.

    Returns a FastAPI dependency callable.
    """
    def _require_auth_dep(request: Request):
        user = get_user_from_request(request)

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


def require_write_access():
    """Dependency that requires the user to have write/CUD access (admin or developer)."""
    def _dep(request: Request):
        user = get_user_from_request(request)
        if user["role"] not in ADMIN_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Write access required. Role must be admin or developer.",
            )
        return user
    return _dep


def require_read_access():
    """Dependency that requires the user to be authenticated (any valid role)."""
    def _dep(request: Request):
        user = get_user_from_request(request)
        if user["role"] not in ALL_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Unknown role: {user['role']}",
            )
        return user
    return _dep


def require_admin():
    """Dependency that requires admin role."""
    def _dep(request: Request):
        user = get_user_from_request(request)
        if user["role"] != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin access required.",
            )
        return user
    return _dep
