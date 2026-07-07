"""Organization Service route handlers."""

import uuid
from functools import wraps
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from packages.shared.config import config
from packages.shared import database
from packages.shared.jwt_utils import decode_token
from packages.shared.audit import audit_logger

from .schemas import (
    AddMemberRequest,
    MemberListResponse,
    MemberResponse,
    OrgCreate,
    OrgDetailResponse,
    OrgListResponse,
    OrgResponse,
    OrgUpdate,
    TargetCreate,
    TargetListResponse,
    TargetResponse,
    TargetStatusUpdate,
    TargetUpdate,
    TenantCreate,
    TenantListResponse,
    TenantResponse,
    TenantUpdate,
    allowed_transitions,
    classify_target_type,
    deserialize_list,
    is_valid_transition,
    serialize_list,
)

router = APIRouter(prefix="/orgs", tags=["organizations"])


# ── Auth Middleware ──────────────────────────────────────────────


def require_auth(roles: list[str] | None = None) -> Callable:
    """Dependency that validates JWT and optional RBAC roles."""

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

        user = database.db_pool.fetch_one(
            "SELECT id, email, name, role, is_active FROM users WHERE id = ?",
            (payload["sub"],),
        )
        if not user or not user["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or deactivated",
            )

        if roles is not None and user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        return user

    return _require_auth_dep


# ── Helpers ──────────────────────────────────────────────────────


def _org_to_response(row: dict) -> OrgResponse:
    return OrgResponse(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        owner_id=row["owner_id"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _member_to_response(row: dict) -> MemberResponse:
    return MemberResponse(
        user_id=row["user_id"],
        org_id=row["org_id"],
        role=row["role"],
        joined_at=row["joined_at"],
    )


def _tenant_to_response(row: dict) -> TenantResponse:
    return TenantResponse(
        id=row["id"],
        org_id=row["org_id"],
        name=row["name"],
        slug=row["slug"],
        api_key_namespace=row.get("api_key_namespace", ""),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _target_to_response(row: dict) -> TargetResponse:
    return TargetResponse(
        id=row["id"],
        tenant_id=row["tenant_id"],
        org_id=row["org_id"],
        name=row["name"],
        type=row["type"],
        provider=row.get("provider", ""),
        endpoint_url=row.get("endpoint_url", ""),
        capabilities=deserialize_list(row.get("capabilities", "[]")),
        description=row.get("description", ""),
        tags=deserialize_list(row.get("tags", "[]")),
        classification=row.get("classification", ""),
        status=row.get("status", "REGISTERED"),
        created_by=row.get("created_by", ""),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _check_org_access(user: dict, org_id: str, admin_only: bool = False) -> None:
    """Check that the user has access to an organization."""
    member = database.db_pool.fetch_one(
        "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?",
        (org_id, user["id"]),
    )
    if not member and user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this organization",
        )
    if admin_only and member and member["role"] not in ("admin", "owner") and user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin or owner role required",
        )


def _get_org_or_404(org_id: str) -> dict:
    org = database.db_pool.fetch_one("SELECT * FROM organizations WHERE id = ?", (org_id,))
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return org


def _get_tenant_or_404(tenant_id: str, org_id: str) -> dict:
    tenant = database.db_pool.fetch_one(
        "SELECT * FROM tenants WHERE id = ? AND org_id = ?", (tenant_id, org_id)
    )
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


def _get_target_or_404(target_id: str, tenant_id: str) -> dict:
    target = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ? AND tenant_id = ?", (target_id, tenant_id)
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found")
    return target


def _count_org_admins(org_id: str) -> int:
    """Count how many admin/owner members an org has."""
    row = database.db_pool.fetch_one(
        "SELECT COUNT(*) as cnt FROM org_members WHERE org_id = ? AND role IN ('admin', 'owner')",
        (org_id,),
    )
    return row["cnt"] if row else 0


# ── Organization Routes ───────────────────────────────────────────


@router.get("", response_model=OrgListResponse)
async def list_orgs(user: dict = Depends(require_auth())):
    """List organizations the user belongs to (or all for admins)."""
    if user["role"] == "admin":
        rows = database.db_pool.fetch_all("SELECT * FROM organizations ORDER BY created_at DESC")
    else:
        rows = database.db_pool.fetch_all(
            """SELECT o.* FROM organizations o
               INNER JOIN org_members m ON o.id = m.org_id
               WHERE m.user_id = ?
               ORDER BY o.created_at DESC""",
            (user["id"],),
        )
    return OrgListResponse(
        orgs=[_org_to_response(r) for r in rows],
        total=len(rows),
    )


@router.post("", response_model=OrgResponse, status_code=status.HTTP_201_CREATED)
async def create_org(body: OrgCreate, user: dict = Depends(require_auth())):
    """Create a new organization."""
    # Check name uniqueness
    existing_name = database.db_pool.fetch_one(
        "SELECT id FROM organizations WHERE name = ?", (body.name,)
    )
    if existing_name:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name already exists",
        )

    # Check slug uniqueness
    existing_slug = database.db_pool.fetch_one(
        "SELECT id FROM organizations WHERE slug = ?", (body.slug,)
    )
    if existing_slug:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this slug already exists",
        )

    org_id = str(uuid.uuid4())

    database.db_pool.execute(
        """INSERT INTO organizations (id, name, slug, owner_id)
           VALUES (?, ?, ?, ?)""",
        (org_id, body.name, body.slug, user["id"]),
    )

    # Add creator as owner member
    database.db_pool.execute(
        """INSERT INTO org_members (org_id, user_id, role)
           VALUES (?, ?, ?)""",
        (org_id, user["id"], "owner"),
    )

    created = database.db_pool.fetch_one("SELECT * FROM organizations WHERE id = ?", (org_id,))

    # Audit: org created
    audit_logger.log(
        action="create",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="organization",
        resource_id=org_id,
        new_value={"name": body.name, "slug": body.slug},
    )

    return _org_to_response(created)


@router.get("/{org_id}", response_model=OrgDetailResponse)
async def get_org(org_id: str, user: dict = Depends(require_auth())):
    """Get organization details with members."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id)

    members = database.db_pool.fetch_all(
        "SELECT * FROM org_members WHERE org_id = ?", (org_id,)
    )

    return OrgDetailResponse(
        id=org["id"],
        name=org["name"],
        slug=org["slug"],
        owner_id=org["owner_id"],
        is_active=bool(org["is_active"]),
        created_at=org["created_at"],
        updated_at=org["updated_at"],
        members=[_member_to_response(m) for m in members],
    )


@router.put("/{org_id}", response_model=OrgResponse)
async def update_org(org_id: str, body: OrgUpdate, user: dict = Depends(require_auth())):
    """Update an organization. At least one of name or slug must be provided."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)

    if body.name is None and body.slug is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one of name or slug must be provided",
        )

    # Check name uniqueness if changing
    if body.name is not None and body.name != org["name"]:
        existing = database.db_pool.fetch_one(
            "SELECT id FROM organizations WHERE name = ? AND id != ?", (body.name, org_id)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this name already exists",
            )

    # Check slug uniqueness if changing
    if body.slug is not None and body.slug != org["slug"]:
        existing = database.db_pool.fetch_one(
            "SELECT id FROM organizations WHERE slug = ? AND id != ?", (body.slug, org_id)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this slug already exists",
            )

    updates = []
    params = []
    if body.name is not None:
        updates.append("name = ?")
        params.append(body.name)
    if body.slug is not None:
        updates.append("slug = ?")
        params.append(body.slug)
    updates.append("updated_at = datetime('now')")
    params.append(org_id)

    database.db_pool.execute(
        f"UPDATE organizations SET {', '.join(updates)} WHERE id = ?",
        tuple(params),
    )

    updated = database.db_pool.fetch_one("SELECT * FROM organizations WHERE id = ?", (org_id,))

    # Audit: org updated
    audit_logger.log(
        action="update",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="organization",
        resource_id=org_id,
        old_value={"name": org["name"], "slug": org["slug"]},
        new_value={"name": updated["name"], "slug": updated["slug"]},
    )

    return _org_to_response(updated)


@router.delete("/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_org(org_id: str, user: dict = Depends(require_auth())):
    """Delete an organization. Only the owner or platform admin can delete."""
    org = _get_org_or_404(org_id)

    # Only owner or platform admin can delete
    if user["role"] != "admin":
        member = database.db_pool.fetch_one(
            "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?",
            (org_id, user["id"]),
        )
        if not member or member["role"] != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the organization owner or platform admin can delete an organization",
            )

    database.db_pool.execute("DELETE FROM org_members WHERE org_id = ?", (org_id,))
    database.db_pool.execute("DELETE FROM organizations WHERE id = ?", (org_id,))

    # Audit: org deleted
    audit_logger.log(
        action="delete",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="organization",
        resource_id=org_id,
        old_value={"name": org["name"], "slug": org["slug"]},
    )


# ── Member Routes ─────────────────────────────────────────────────


@router.post("/{org_id}/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
async def add_member(
    org_id: str,
    body: AddMemberRequest,
    user: dict = Depends(require_auth()),
):
    """Add a member to an organization."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)

    # Check target user exists
    target_user = database.db_pool.fetch_one("SELECT id FROM users WHERE id = ?", (body.user_id,))
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Check not already a member
    existing = database.db_pool.fetch_one(
        "SELECT * FROM org_members WHERE org_id = ? AND user_id = ?",
        (org_id, body.user_id),
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization",
        )

    database.db_pool.execute(
        """INSERT INTO org_members (org_id, user_id, role)
           VALUES (?, ?, ?)""",
        (org_id, body.user_id, body.role),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM org_members WHERE org_id = ? AND user_id = ?",
        (org_id, body.user_id),
    )
    return _member_to_response(created)


@router.get("/{org_id}/members", response_model=MemberListResponse)
async def list_members(org_id: str, user: dict = Depends(require_auth())):
    """List all members of an organization."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id)

    members = database.db_pool.fetch_all(
        "SELECT * FROM org_members WHERE org_id = ?", (org_id,)
    )
    return MemberListResponse(
        members=[_member_to_response(m) for m in members],
        total=len(members),
    )


@router.delete("/{org_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    org_id: str,
    user_id: str,
    user: dict = Depends(require_auth()),
):
    """Remove a member from an organization. Cannot remove the last admin."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)

    # Check member exists
    member = database.db_pool.fetch_one(
        "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?",
        (org_id, user_id),
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    # Enforce at least 1 admin rule
    if member["role"] in ("admin", "owner"):
        admin_count = _count_org_admins(org_id)
        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove the last admin from the organization. "
                       "Assign another admin first.",
            )

    database.db_pool.execute(
        "DELETE FROM org_members WHERE org_id = ? AND user_id = ?",
        (org_id, user_id),
    )


# ── Tenant Routes ─────────────────────────────────────────────────


@router.post("/{org_id}/tenants", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    org_id: str,
    body: TenantCreate,
    user: dict = Depends(require_auth()),
):
    """Create a new tenant within an organization."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)

    # Check slug uniqueness within org
    existing = database.db_pool.fetch_one(
        "SELECT id FROM tenants WHERE org_id = ? AND slug = ?", (org_id, body.slug)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A tenant with this slug already exists in this organization",
        )

    tenant_id = str(uuid.uuid4())
    database.db_pool.execute(
        """INSERT INTO tenants (id, org_id, name, slug, api_key_namespace)
           VALUES (?, ?, ?, ?, ?)""",
        (tenant_id, org_id, body.name, body.slug, body.api_key_namespace),
    )

    created = database.db_pool.fetch_one("SELECT * FROM tenants WHERE id = ?", (tenant_id,))

    # Audit: tenant created
    audit_logger.log(
        action="create",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="tenant",
        resource_id=tenant_id,
        new_value={"name": body.name, "slug": body.slug, "org_id": org_id},
    )

    return _tenant_to_response(created)


@router.get("/{org_id}/tenants", response_model=TenantListResponse)
async def list_tenants(
    org_id: str,
    user: dict = Depends(require_auth()),
):
    """List all tenants in an organization."""
    org = _get_org_or_404(org_id)
    _check_org_access(user, org_id)

    tenants = database.db_pool.fetch_all(
        "SELECT * FROM tenants WHERE org_id = ? ORDER BY created_at DESC", (org_id,)
    )
    return TenantListResponse(
        tenants=[_tenant_to_response(t) for t in tenants],
        total=len(tenants),
    )


@router.get("/{org_id}/tenants/{tenant_id}", response_model=TenantResponse)
async def get_tenant(
    org_id: str,
    tenant_id: str,
    user: dict = Depends(require_auth()),
):
    """Get a specific tenant by ID."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id)
    tenant = _get_tenant_or_404(tenant_id, org_id)
    return _tenant_to_response(tenant)


@router.put("/{org_id}/tenants/{tenant_id}", response_model=TenantResponse)
async def update_tenant(
    org_id: str,
    tenant_id: str,
    body: TenantUpdate,
    user: dict = Depends(require_auth()),
):
    """Update a tenant's properties."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)
    tenant = _get_tenant_or_404(tenant_id, org_id)

    if body.name is None and body.slug is None and body.api_key_namespace is None and body.is_active is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field must be provided for update",
        )

    # Check slug uniqueness if changing
    if body.slug is not None and body.slug != tenant["slug"]:
        existing = database.db_pool.fetch_one(
            "SELECT id FROM tenants WHERE org_id = ? AND slug = ? AND id != ?",
            (org_id, body.slug, tenant_id),
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A tenant with this slug already exists in this organization",
            )

    updates = []
    params = []
    if body.name is not None:
        updates.append("name = ?")
        params.append(body.name)
    if body.slug is not None:
        updates.append("slug = ?")
        params.append(body.slug)
    if body.api_key_namespace is not None:
        updates.append("api_key_namespace = ?")
        params.append(body.api_key_namespace)
    if body.is_active is not None:
        updates.append("is_active = ?")
        params.append(1 if body.is_active else 0)
    updates.append("updated_at = datetime('now')")
    params.append(tenant_id)

    database.db_pool.execute(
        f"UPDATE tenants SET {', '.join(updates)} WHERE id = ?",
        tuple(params),
    )

    updated = database.db_pool.fetch_one("SELECT * FROM tenants WHERE id = ?", (tenant_id,))
    return _tenant_to_response(updated)


@router.delete("/{org_id}/tenants/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tenant(
    org_id: str,
    tenant_id: str,
    user: dict = Depends(require_auth()),
):
    """Delete a tenant and all its targets."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)
    _get_tenant_or_404(tenant_id, org_id)

    database.db_pool.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))

    # Audit: tenant deleted
    tenant_info = database.db_pool.fetch_one("SELECT name, slug FROM tenants WHERE id = ?", (tenant_id,)) or {}
    audit_logger.log(
        action="delete",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="tenant",
        resource_id=tenant_id,
        old_value={"name": tenant_info.get("name", ""), "slug": tenant_info.get("slug", "")},
    )


# ── AI Inventory (Target) Routes ──────────────────────────────────


@router.post(
    "/{org_id}/tenants/{tenant_id}/targets",
    response_model=TargetResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_target(
    org_id: str,
    tenant_id: str,
    body: TargetCreate,
    user: dict = Depends(require_auth()),
):
    """Register a new AI system target within a tenant."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id)
    _get_tenant_or_404(tenant_id, org_id)

    classification = classify_target_type(body.type)
    target_id = str(uuid.uuid4())

    database.db_pool.execute(
        """INSERT INTO targets
           (id, tenant_id, org_id, name, type, provider, endpoint_url,
            capabilities, description, tags, classification, status, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'REGISTERED', ?)""",
        (
            target_id,
            tenant_id,
            org_id,
            body.name,
            body.type,
            body.provider,
            body.endpoint_url,
            serialize_list(body.capabilities),
            body.description,
            serialize_list(body.tags),
            classification,
            user["id"],
        ),
    )

    created = database.db_pool.fetch_one("SELECT * FROM targets WHERE id = ?", (target_id,))

    # Audit: target created
    audit_logger.log(
        action="create",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        new_value={"name": body.name, "type": body.type, "status": "REGISTERED"},
    )

    return _target_to_response(created)


@router.get("/{org_id}/tenants/{tenant_id}/targets", response_model=TargetListResponse)
async def list_targets(
    org_id: str,
    tenant_id: str,
    search: str | None = Query(default=None, description="Search by name or description"),
    type: str | None = Query(default=None, description="Filter by AI type"),
    status: str | None = Query(default=None, description="Filter by lifecycle status"),
    tag: str | None = Query(default=None, description="Filter by tag"),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    user: dict = Depends(require_auth()),
):
    """List AI targets with optional search, filter, and pagination."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id)
    _get_tenant_or_404(tenant_id, org_id)

    # Build query dynamically
    conditions = ["t.tenant_id = ?"]
    params: list = [tenant_id]

    if search:
        conditions.append("(t.name LIKE ? OR t.description LIKE ?)")
        search_term = f"%{search}%"
        params.extend([search_term, search_term])

    if type:
        conditions.append("t.type = ?")
        params.append(type)

    if status:
        conditions.append("t.status = ?")
        params.append(status)

    if tag:
        conditions.append("t.tags LIKE ?")
        params.append(f'%"{tag}"%')

    where_clause = " AND ".join(conditions)

    # Get total count
    count_row = database.db_pool.fetch_one(
        f"SELECT COUNT(*) as cnt FROM targets t WHERE {where_clause}",
        tuple(params),
    )
    total = count_row["cnt"] if count_row else 0

    # Get paginated results
    offset = (page - 1) * page_size
    rows = database.db_pool.fetch_all(
        f"SELECT t.* FROM targets t WHERE {where_clause} ORDER BY t.created_at DESC LIMIT ? OFFSET ?",
        tuple(params + [page_size, offset]),
    )

    return TargetListResponse(
        targets=[_target_to_response(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{org_id}/tenants/{tenant_id}/targets/{target_id}", response_model=TargetResponse)
async def get_target(
    org_id: str,
    tenant_id: str,
    target_id: str,
    user: dict = Depends(require_auth()),
):
    """Get a single AI target by ID."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id)
    _get_tenant_or_404(tenant_id, org_id)
    target = _get_target_or_404(target_id, tenant_id)
    return _target_to_response(target)


@router.put("/{org_id}/tenants/{tenant_id}/targets/{target_id}", response_model=TargetResponse)
async def update_target(
    org_id: str,
    tenant_id: str,
    target_id: str,
    body: TargetUpdate,
    user: dict = Depends(require_auth()),
):
    """Update an AI target's metadata."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id)
    _get_tenant_or_404(tenant_id, org_id)
    target = _get_target_or_404(target_id, tenant_id)

    if all(v is None for v in [body.name, body.type, body.provider, body.endpoint_url,
                                 body.capabilities, body.description, body.tags]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field must be provided for update",
        )

    updates = []
    params = []
    if body.name is not None:
        updates.append("name = ?")
        params.append(body.name)
    if body.type is not None:
        updates.append("type = ?")
        params.append(body.type)
        # Re-classify if type changes
        updates.append("classification = ?")
        params.append(classify_target_type(body.type))
    if body.provider is not None:
        updates.append("provider = ?")
        params.append(body.provider)
    if body.endpoint_url is not None:
        updates.append("endpoint_url = ?")
        params.append(body.endpoint_url)
    if body.capabilities is not None:
        updates.append("capabilities = ?")
        params.append(serialize_list(body.capabilities))
    if body.description is not None:
        updates.append("description = ?")
        params.append(body.description)
    if body.tags is not None:
        updates.append("tags = ?")
        params.append(serialize_list(body.tags))
    updates.append("updated_at = datetime('now')")
    params.append(target_id)

    database.db_pool.execute(
        f"UPDATE targets SET {', '.join(updates)} WHERE id = ?",
        tuple(params),
    )

    updated = database.db_pool.fetch_one("SELECT * FROM targets WHERE id = ?", (target_id,))

    # Audit: target updated
    audit_logger.log(
        action="update",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value={"name": target["name"], "type": target["type"], "status": target["status"]},
        new_value={"name": updated["name"], "type": updated["type"], "status": updated["status"]},
    )

    return _target_to_response(updated)


@router.delete(
    "/{org_id}/tenants/{tenant_id}/targets/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_target(
    org_id: str,
    tenant_id: str,
    target_id: str,
    user: dict = Depends(require_auth()),
):
    """Delete an AI target."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)
    _get_tenant_or_404(tenant_id, org_id)
    _get_target_or_404(target_id, tenant_id)

    database.db_pool.execute("DELETE FROM targets WHERE id = ? AND tenant_id = ?", (target_id, tenant_id))

    # Audit: target deleted
    target_info = database.db_pool.fetch_one("SELECT name, type FROM targets WHERE id = ?", (target_id,)) or {}
    audit_logger.log(
        action="delete",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value={"name": target_info.get("name", ""), "type": target_info.get("type", "")},
    )


# ── AI Inventory Lifecycle Routes ─────────────────────────────────


@router.put(
    "/{org_id}/tenants/{tenant_id}/targets/{target_id}/status",
    response_model=TargetResponse,
)
async def update_target_status(
    org_id: str,
    tenant_id: str,
    target_id: str,
    body: TargetStatusUpdate,
    user: dict = Depends(require_auth()),
):
    """Transition a target's lifecycle status (REGISTERED → ACTIVE → ARCHIVED)."""
    _get_org_or_404(org_id)
    _check_org_access(user, org_id, admin_only=True)
    _get_tenant_or_404(tenant_id, org_id)
    target = _get_target_or_404(target_id, tenant_id)

    current_status = target["status"]
    new_status = body.status.value

    if not is_valid_transition(current_status, new_status):
        allowed = allowed_transitions(current_status)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition from '{current_status}' to '{new_status}'. "
                   f"Allowed transitions: {allowed or 'none (terminal state)'}",
        )

    database.db_pool.execute(
        "UPDATE targets SET status = ?, updated_at = datetime('now') WHERE id = ?",
        (new_status, target_id),
    )

    updated = database.db_pool.fetch_one("SELECT * FROM targets WHERE id = ?", (target_id,))

    # Audit: target status changed
    audit_logger.log(
        action="status_change",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value={"status": current_status},
        new_value={"status": new_status},
    )

    return _target_to_response(updated)
