"""Assessment Execution Service — Route handlers.

CI-0002a endpoints:
  POST   /orgs/{org_id}/targets/{target_id}/assessments   — trigger assessment
  GET    /assessments/{assessment_id}                      — status & findings
  GET    /orgs/{org_id}/assessments                        — history
  PATCH  /assessments/{assessment_id}/status               — status transition
  PATCH  /assessments/{assessment_id}/findings             — attach findings
"""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from packages.shared import database
from packages.shared.audit import audit_logger
from packages.shared.rbac import (
    require_read_access,
    require_write_access,
    get_user_from_request,
    ADMIN_ROLES,
)

from .schemas import (
    AssessmentFinding,
    AssessmentFindingsUpdate,
    AssessmentListResponse,
    AssessmentModule,
    AssessmentResponse,
    AssessmentStatus,
    AssessmentStatusUpdate,
    EvidenceRef,
    TriggerAssessmentRequest,
    ALLOWED_TRANSITIONS,
    deserialize_findings,
    deserialize_evidence_refs,
    deserialize_modules,
    is_valid_transition,
    now_iso,
    serialize_findings,
    serialize_evidence_refs,
    serialize_modules,
)
from .queue import get_queue, get_runner

router = APIRouter(tags=["assessments"])


# ── Helpers ────────────────────────────────────────────────────────

MISSION_PREFIX = "AISP-MISSION-"

ALL_MODULES = [m.value for m in AssessmentModule]


def _generate_mission_id() -> str:
    """Generate a unique UAE-compatible mission identifier."""
    short_uuid = uuid.uuid4().hex[:8].upper()
    return f"{MISSION_PREFIX}{short_uuid}"


def _row_to_response(row: dict) -> AssessmentResponse:
    """Convert a database row to an AssessmentResponse."""
    return AssessmentResponse(
        id=row["id"],
        mission_id=row["mission_id"],
        target_id=row["target_id"],
        org_id=row["org_id"],
        status=AssessmentStatus(row["status"]),
        modules=deserialize_modules(row.get("modules", "[]")),
        findings=deserialize_findings(row.get("findings", "[]")),
        evidence_refs=deserialize_evidence_refs(row.get("evidence_refs", "[]")),
        notes=row.get("notes", ""),
        priority=row.get("priority", 5),
        created_by=row.get("created_by", ""),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
        started_at=row.get("started_at"),
        completed_at=row.get("completed_at"),
        certified_at=row.get("certified_at"),
    )


def _enrich_from_queue(row: dict) -> dict:
    """Merge in-memory queue state into a DB row for live status.

    Queue timestamps and findings are merged in, but DB status is
    preferred (the DB is the source of truth).
    """
    q = get_queue()
    qs = q.get_status(row["id"])
    if qs:
        enriched = dict(row)
        # Only enrich timestamps from queue — DB status is authoritative
        if qs.get("started_at") and not enriched.get("started_at"):
            enriched["started_at"] = qs["started_at"]
        if qs.get("completed_at") and not enriched.get("completed_at"):
            enriched["completed_at"] = qs["completed_at"]
        if qs.get("certified_at") and not enriched.get("certified_at"):
            enriched["certified_at"] = qs["certified_at"]

        # Merge queue-side findings / evidence
        from .queue import InMemoryAssessmentQueue
        if isinstance(q, InMemoryAssessmentQueue):
            queue_findings = q.get_findings(row["id"])
            if queue_findings:
                enriched["findings"] = json.dumps(queue_findings, default=str)
            queue_evidence = q.get_evidence_refs(row["id"])
            if queue_evidence:
                enriched["evidence_refs"] = json.dumps(queue_evidence, default=str)
            queue_error = q.get_error(row["id"])
            if queue_error:
                enriched["error"] = queue_error
        return enriched
    return row


# ── Routes ─────────────────────────────────────────────────────────


@router.post(
    "/orgs/{org_id}/targets/{target_id}/assessments",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def trigger_assessment(
    org_id: str,
    target_id: str,
    body: TriggerAssessmentRequest,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Trigger a new UAE-compatible AI security assessment against a target.

    Creates an assessment record with QUEUED status and enqueues it for
    background execution. Returns immediately with the assessment ID.

    Args:
        org_id: Organization ID
        target_id: Target AI system ID within the org
        body: Assessment trigger parameters (modules, notes, priority)
    """
    # Verify organization exists
    org = database.db_pool.fetch_one(
        "SELECT id FROM organizations WHERE id = ?", (org_id,)
    )
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    # Verify target exists and belongs to org
    target = database.db_pool.fetch_one(
        "SELECT id, name FROM targets WHERE id = ? AND org_id = ?",
        (target_id, org_id),
    )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target not found in this organization",
        )

    # Determine modules to run
    modules = [m.value for m in body.modules] if body.modules else ALL_MODULES

    # Create assessment record
    assessment_id = str(uuid.uuid4())
    mission_id = _generate_mission_id()

    database.db_pool.execute(
        """INSERT INTO assessments
           (id, mission_id, target_id, org_id, status, modules,
            findings, evidence_refs, notes, priority, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            assessment_id,
            mission_id,
            target_id,
            org_id,
            AssessmentStatus.QUEUED.value,
            serialize_modules(modules),
            "[]",
            "[]",
            body.notes or "",
            body.priority,
            user["id"],
        ),
    )

    # Enqueue for background execution
    q = get_queue()
    q.enqueue(assessment_id, target_id, org_id, modules, body.priority)

    # Audit: assessment triggered
    audit_logger.log(
        action="create",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="assessment",
        resource_id=assessment_id,
        new_value={
            "mission_id": mission_id,
            "target_id": target_id,
            "org_id": org_id,
            "modules": modules,
            "status": AssessmentStatus.QUEUED.value,
            "target_name": target["name"],
        },
        ip_address=request.client.host if request.client else "",
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )
    created = _enrich_from_queue(created)
    return _row_to_response(created)


@router.get(
    "/assessments/{assessment_id}",
    response_model=AssessmentResponse,
)
async def get_assessment(
    assessment_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get the full status and findings for a specific assessment.

    Returns the assessment record with current lifecycle status, module results,
    findings, and evidence references.
    """
    row = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found",
        )

    # Enrich with live queue state
    seat = _enrich_from_queue(row)

    # Audit: assessment read
    audit_logger.log(
        action="read",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="assessment",
        resource_id=assessment_id,
        ip_address=request.client.host if request.client else "",
    )

    return _row_to_response(seat)


@router.get(
    "/orgs/{org_id}/assessments",
    response_model=AssessmentListResponse,
)
async def list_assessments(
    org_id: str,
    request: Request,
    status_filter: str | None = Query(
        default=None,
        alias="status",
        description="Filter by assessment status",
    ),
    target_id: str | None = Query(
        default=None,
        description="Filter by target ID",
    ),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_read_access()),
):
    """List all assessments for an organization.

    Supports filtering by status and target_id, with pagination.
    Results are ordered by creation date (newest first).
    """
    # Verify organization exists
    org = database.db_pool.fetch_one(
        "SELECT id FROM organizations WHERE id = ?", (org_id,)
    )
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    conditions = ["a.org_id = ?"]
    params: list = [org_id]

    if status_filter:
        conditions.append("a.status = ?")
        params.append(status_filter.upper())

    if target_id:
        conditions.append("a.target_id = ?")
        params.append(target_id)

    where_clause = "WHERE " + " AND ".join(conditions)

    count_params = tuple(params)
    params.extend([limit, offset])

    rows = database.db_pool.fetch_all(
        f"""SELECT a.* FROM assessments a
            {where_clause}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    count_row = database.db_pool.fetch_one(
        f"SELECT COUNT(*) as cnt FROM assessments a {where_clause}",
        count_params,
    )
    total = count_row["cnt"] if count_row else 0

    # Enrich each row with live queue state
    enriched_rows = [_enrich_from_queue(r) for r in rows]

    # Audit: assessment list read
    audit_logger.log(
        action="list",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="assessment",
        ip_address=request.client.host if request.client else "",
    )

    return AssessmentListResponse(
        assessments=[_row_to_response(r) for r in enriched_rows],
        total=total,
    )


@router.patch(
    "/assessments/{assessment_id}/status",
    response_model=AssessmentResponse,
)
async def update_assessment_status(
    assessment_id: str,
    body: AssessmentStatusUpdate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Update the status of an assessment (e.g. certify, fail).

    Validates that the status transition is allowed per the lifecycle
    state machine.

    This is typically called by the background runner, but can be used
    for manual intervention (certifying completed assessments, marking
    as failed).
    """
    row = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found",
        )

    current_status = AssessmentStatus(row["status"])
    new_status = body.status

    if not is_valid_transition(current_status, new_status):
        allowed = ", ".join(
            s.value for s in ALLOWED_TRANSITIONS.get(current_status, set())
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition from {current_status.value} to "
                   f"{new_status.value}. Allowed transitions: {allowed or 'none (terminal)'}",
        )

    # Update timestamps based on target status
    extra_sets = ""
    extra_params: list = []
    if new_status == AssessmentStatus.CERTIFIED:
        extra_sets = ", certified_at = ?"
        extra_params.append(now_iso())
    elif new_status in (AssessmentStatus.FAILED, AssessmentStatus.COMPLETED):
        if new_status == AssessmentStatus.FAILED:
            extra_sets = ", completed_at = ?"
            extra_params.append(now_iso())
        # COMPLETED timestamp is set by the background runner via queue

    database.db_pool.execute(
        f"""UPDATE assessments
            SET status = ?, updated_at = ?{extra_sets}
            WHERE id = ?""",
        tuple([new_status.value, now_iso()] + extra_params + [assessment_id]),
    )

    updated = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )

    # Also update queue state if applicable
    q = get_queue()
    if new_status == AssessmentStatus.CERTIFIED:
        q.certify(assessment_id)
    elif new_status == AssessmentStatus.FAILED:
        q.fail(assessment_id, body.reason or "Manually failed")

    # Audit
    audit_logger.log(
        action="status_change",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="assessment",
        resource_id=assessment_id,
        old_value={"status": current_status.value},
        new_value={"status": new_status.value, "reason": body.reason},
        ip_address=request.client.host if request.client else "",
    )

    updated = _enrich_from_queue(updated)
    return _row_to_response(updated)


@router.patch(
    "/assessments/{assessment_id}/findings",
    response_model=AssessmentResponse,
)
async def update_assessment_findings(
    assessment_id: str,
    body: AssessmentFindingsUpdate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Attach or update findings for an assessment.

    Findings are validated against the UAE module/schema contract
    before being persisted.

    This is typically called by the background runner after module
    execution completes.
    """
    row = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found",
        )

    # Validate findings
    findings_dicts = [f.model_dump() for f in body.findings]
    evidence_dicts = [e.model_dump() for e in (body.evidence_refs or [])]

    database.db_pool.execute(
        """UPDATE assessments
           SET findings = ?, evidence_refs = ?, updated_at = ?
           WHERE id = ?""",
        (
            serialize_findings(findings_dicts),
            serialize_evidence_refs(evidence_dicts),
            now_iso(),
            assessment_id,
        ),
    )

    updated = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )

    # Audit
    audit_logger.log(
        action="findings_update",
        user_id=user["id"],
        user_email=user["email"],
        resource_type="assessment",
        resource_id=assessment_id,
        new_value={
            "findings_count": len(findings_dicts),
            "evidence_refs_count": len(evidence_dicts),
        },
        ip_address=request.client.host if request.client else "",
    )

    updated = _enrich_from_queue(updated)
    return _row_to_response(updated)


@router.get("/assessments/queue/depth")
async def get_queue_depth(
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get the current assessment queue depth (for monitoring)."""
    q = get_queue()
    return {
        "queue_depth": q.get_queue_depth(),
        "service": "assessment",
    }
