"""Targets (AI Systems) Service route handlers.

Full CRUD with RBAC enforcement, audit logging, search, and archival.
"""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status

from packages.shared import database
from packages.shared.audit import audit_logger
from packages.shared.rbac import (
    require_write_access,
    require_read_access,
    get_user_from_request,
    ADMIN_ROLES,
)
from packages.shared.validation import sanitize_string, check_xss_in_dict

from .schemas import (
    TargetCreate,
    TargetListResponse,
    TargetResponse,
    TargetSearchRequest,
    TargetUpdate,
)

router = APIRouter(prefix="/targets", tags=["targets"])


# ── Helpers ────────────────────────────────────────────────────────


def _row_to_response(row: dict) -> TargetResponse:
    """Convert a database row to a TargetResponse."""
    return TargetResponse(
        id=row["id"],
        tenant_id=row["tenant_id"],
        org_id=row["org_id"],
        name=row["name"],
        type=row["type"],
        provider=row.get("provider", ""),
        endpoint_url=row.get("endpoint_url", ""),
        capabilities=row.get("capabilities", "[]"),
        description=row.get("description", ""),
        tags=row.get("tags", "[]"),
        classification=row.get("classification", ""),
        status=row.get("status", "REGISTERED"),
        created_by=row.get("created_by", ""),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
    )


def _get_target_or_404(target_id: str) -> dict:
    """Fetch a target by ID or raise 404."""
    target = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target not found",
        )
    return target


# ── Routes ─────────────────────────────────────────────────────────


@router.get("", response_model=TargetListResponse)
async def list_targets(
    request: Request,
    tenant_id: str | None = None,
    type: str | None = None,
    status: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user: dict = Depends(require_read_access()),
):
    """List targets with optional filtering.

    Filters:
        tenant_id: Filter by tenant
        type: Filter by target type
        status: Filter by status
        search: Full-text search on name and description
    """
    conditions = []
    params = []

    if tenant_id:
        conditions.append("t.tenant_id = ?")
        params.append(tenant_id)
    if type:
        conditions.append("t.type = ?")
        params.append(type)
    if status:
        conditions.append("t.status = ?")
        params.append(status)
    if search:
        conditions.append("(t.name LIKE ? OR t.description LIKE ?)")
        search_param = f"%{search}%"
        params.extend([search_param, search_param])

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.extend([limit, offset])

    rows = database.db_pool.fetch_all(
        f"""SELECT t.* FROM targets t
            {where_clause}
            ORDER BY t.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    count_row = database.db_pool.fetch_one(
        f"SELECT COUNT(*) as cnt FROM targets t {where_clause}",
        tuple(params[:-2]) if params else (),
    )
    total = count_row["cnt"] if count_row else 0

    # Audit: list targets read
    audit_logger.log(
        action="list",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        ip_address=request.client.host if request.client else "",
    )

    return TargetListResponse(
        targets=[_row_to_response(r) for r in rows],
        total=total,
    )


@router.post("", response_model=TargetResponse, status_code=status.HTTP_201_CREATED)
async def create_target(
    body: TargetCreate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Register a new AI system target.

    Requires admin or developer role.
    """
    # XSS check on text fields
    xss_fields = ["name", "description", "provider", "endpoint_url", "classification"]
    body_dict = body.model_dump()
    xss_issues = []
    for field in xss_fields:
        val = body_dict.get(field, "")
        from packages.shared.validation import detect_xss
        if isinstance(val, str) and detect_xss(val):
            xss_issues.append(field)

    if xss_issues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Potential XSS detected in fields: {', '.join(xss_issues)}",
        )

    # Verify tenant exists
    tenant = database.db_pool.fetch_one(
        "SELECT id FROM tenants WHERE id = ?", (body.tenant_id,)
    )
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{body.tenant_id}' not found",
        )

    target_id = str(uuid.uuid4())

    database.db_pool.execute(
        """INSERT INTO targets
           (id, tenant_id, org_id, name, type, provider, endpoint_url,
            capabilities, description, tags, classification, status, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            target_id,
            body.tenant_id,
            body.org_id,
            sanitize_string(body.name),
            body.type,
            body.provider,
            body.endpoint_url,
            json.dumps(body.capabilities),
            sanitize_string(body.description),
            json.dumps(body.tags),
            body.classification,
            "REGISTERED",
            user["id"],
        ),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )

    # Audit: target created
    audit_logger.log(
        action="create",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        new_value={"name": body.name, "type": body.type, "status": "REGISTERED"},
        ip_address=request.client.host if request.client else "",
        tenant_id=body.tenant_id,
    )

    return _row_to_response(created)


@router.get("/{target_id}", response_model=TargetResponse)
async def get_target(
    target_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get a single target by ID."""
    target = _get_target_or_404(target_id)

    # Audit: target read
    audit_logger.log(
        action="read",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        ip_address=request.client.host if request.client else "",
    )

    return _row_to_response(target)


@router.put("/{target_id}", response_model=TargetResponse)
async def update_target(
    target_id: str,
    body: TargetUpdate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Update an existing target.

    Requires admin or developer role.
    """
    target = _get_target_or_404(target_id)

    old_state = {
        "name": target["name"],
        "type": target["type"],
        "status": target["status"],
        "description": target["description"],
    }

    updates = {}
    if body.name is not None:
        updates["name"] = sanitize_string(body.name)
    if body.type is not None:
        updates["type"] = body.type
    if body.provider is not None:
        updates["provider"] = body.provider
    if body.endpoint_url is not None:
        updates["endpoint_url"] = body.endpoint_url
    if body.capabilities is not None:
        updates["capabilities"] = json.dumps(body.capabilities)
    if body.description is not None:
        updates["description"] = sanitize_string(body.description)
    if body.tags is not None:
        updates["tags"] = json.dumps(body.tags)
    if body.classification is not None:
        updates["classification"] = body.classification
    if body.status is not None:
        updates["status"] = body.status

    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [target_id]
        database.db_pool.execute(
            f"UPDATE targets SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
            tuple(values),
        )

    updated = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )

    # Audit: target updated
    audit_logger.log(
        action="update",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value=old_state,
        new_value={"name": updated["name"], "type": updated["type"], "status": updated["status"]},
        ip_address=request.client.host if request.client else "",
    )

    return _row_to_response(updated)


@router.post("/{target_id}/archive", response_model=TargetResponse)
async def archive_target(
    target_id: str,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Archive a target (soft-delete by setting status to ARCHIVED).

    Requires admin or developer role.
    """
    target = _get_target_or_404(target_id)

    if target["status"] == "ARCHIVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target is already archived",
        )

    old_status = target["status"]
    database.db_pool.execute(
        "UPDATE targets SET status = 'ARCHIVED', updated_at = datetime('now') WHERE id = ?",
        (target_id,),
    )

    updated = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )

    # Audit: target archived
    audit_logger.log(
        action="archive",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value={"status": old_status},
        new_value={"status": "ARCHIVED"},
        ip_address=request.client.host if request.client else "",
    )

    return _row_to_response(updated)


@router.delete("/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(
    target_id: str,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Permanently delete a target.

    Requires admin role (developers can archive but not delete).
    """
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can permanently delete targets",
        )

    target = _get_target_or_404(target_id)

    database.db_pool.execute("DELETE FROM targets WHERE id = ?", (target_id,))

    # Audit: target deleted
    audit_logger.log(
        action="delete",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        resource_id=target_id,
        old_value={"name": target["name"], "type": target["type"]},
        ip_address=request.client.host if request.client else "",
    )


@router.post("/search", response_model=TargetListResponse)
async def search_targets(
    body: TargetSearchRequest,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Search targets with advanced filtering."""
    conditions = []
    params = []

    if body.query:
        conditions.append("(t.name LIKE ? OR t.description LIKE ?)")
        search_param = f"%{body.query}%"
        params.extend([search_param, search_param])
    if body.type:
        conditions.append("t.type = ?")
        params.append(body.type)
    if body.status:
        conditions.append("t.status = ?")
        params.append(body.status)
    if body.tenant_id:
        conditions.append("t.tenant_id = ?")
        params.append(body.tenant_id)
    if body.tags:
        # Search for targets that have all specified tags
        for tag in body.tags:
            conditions.append("t.tags LIKE ?")
            params.append(f"%{tag}%")

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.extend([body.limit, body.offset])

    rows = database.db_pool.fetch_all(
        f"""SELECT t.* FROM targets t
            {where_clause}
            ORDER BY t.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    count_row = database.db_pool.fetch_one(
        f"SELECT COUNT(*) as cnt FROM targets t {where_clause}",
        tuple(params[:-2]) if params else (),
    )
    total = count_row["cnt"] if count_row else 0

    # Audit: search performed
    audit_logger.log(
        action="search",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="target",
        ip_address=request.client.host if request.client else "",
    )

    return TargetListResponse(
        targets=[_row_to_response(r) for r in rows],
        total=total,
    )
