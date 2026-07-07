"""Monitoring Service API routes.

Endpoints:
  POST   /monitoring/baseline          — Store config baseline
  GET    /monitoring/baseline/{id}     — Get baseline by target
  POST   /monitoring/detect            — Run change detection
  POST   /monitoring/run               — Run monitoring checks
  GET    /monitoring/assessments       — List assessments
  GET    /monitoring/assessments/{id}  — Get assessment detail
  POST   /monitoring/assessments       — Trigger assessment
  GET    /monitoring/posture/{org_id}  — Get posture score
  GET    /monitoring/schedules         — List schedules
  POST   /monitoring/schedules         — Create schedule
  PUT    /monitoring/schedules/{id}    — Update schedule
  DELETE /monitoring/schedules/{id}    — Delete schedule
  POST   /monitoring/webhooks          — Register webhook
  GET    /monitoring/webhooks          — List webhooks
  GET    /monitoring/webhooks/{id}/deliveries — Webhook deliveries
"""

import json
from fastapi import APIRouter, Depends, HTTPException, Request, status

import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))


from packages.shared.rbac import require_read_access, require_write_access, require_admin
from packages.shared.audit import audit_logger

from . import monitor as mon
from . import scheduler as sched
from .schemas import (
    ConfigHashCreate, ConfigHashResponse,
    ChangeDetectionResult,
    ScheduleCreate, ScheduleResponse,
    AssessmentTriggerRequest, AssessmentResponse,
    PostureSummary,
    WebhookConfig, WebhookCreate,
    MonitorRunRequest, MonitorRunResponse,
)

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


# ── Baseline Management ────────────────────────────────────────────

@router.post("/baseline", status_code=status.HTTP_201_CREATED)
async def store_baseline(
    body: ConfigHashCreate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Store a config hash baseline for a target."""
    result = mon.store_baseline(
        target_id=body.target_id,
        tenant_id=body.tenant_id,
        org_id=body.org_id,
        config_snapshot=body.config_snapshot,
    )
    return result


@router.get("/baseline/{target_id}")
async def get_baseline(
    target_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get the current baseline hash for a target."""
    baseline = mon.get_baseline(target_id)
    if not baseline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No baseline found for this target",
        )
    return dict(baseline)


# ── Change Detection ───────────────────────────────────────────────

@router.post("/detect", response_model=dict)
async def detect_changes(
    body: dict,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Run change detection for a specific target.

    Body: {"target_id": "...", "tenant_id": "...", "org_id": "..."}
    """
    target_id = body.get("target_id", "")
    tenant_id = body.get("tenant_id", "")
    org_id = body.get("org_id", "")

    if not target_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="target_id is required",
        )

    result = mon.detect_changes(target_id, tenant_id, org_id)
    return result


# ── Monitoring Run ─────────────────────────────────────────────────

@router.post("/run", response_model=dict)
async def run_monitoring(
    body: MonitorRunRequest,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Trigger a monitoring check run.

    Optionally filter by target_id, tenant_id, org_id.
    Set force_reassessment to trigger assessment even without changes.
    """
    result = await sched.run_monitoring_check(
        target_id=body.target_id,
        tenant_id=body.tenant_id,
        org_id=body.org_id,
        force_reassessment=body.force_reassessment,
    )

    audit_logger.log(
        action="monitoring_run",
        user_id=user["id"],
        user_email=user.get("email", ""),
        resource_type="monitoring",
        new_value={
            "targets_checked": result["targets_checked"],
            "changes_detected": result["changes_detected"],
            "assessments_triggered": result["assessments_triggered"],
        },
        ip_address=request.client.host if request.client else "",
    )

    return result


# ── Assessments ────────────────────────────────────────────────────

@router.get("/assessments")
async def list_assessments(
    request: Request,
    target_id: str | None = None,
    tenant_id: str | None = None,
    org_id: str | None = None,
    limit: int = 50,
    user: dict = Depends(require_read_access()),
):
    """List assessments with optional filters."""
    assessments = mon.get_assessments(
        target_id=target_id, tenant_id=tenant_id, org_id=org_id, limit=limit
    )
    return {"assessments": assessments, "total": len(assessments)}


@router.get("/assessments/{assessment_id}")
async def get_assessment(
    assessment_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get a single assessment by ID."""
    assessments = mon.get_assessments(limit=1000)
    for a in assessments:
        if a["id"] == assessment_id:
            return a

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Assessment not found",
    )


@router.post("/assessments", status_code=status.HTTP_201_CREATED)
async def trigger_assessment(
    body: AssessmentTriggerRequest,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Trigger a new assessment for a target.

    This is the primary endpoint for manually triggering assessments.
    Auto-reassessments triggered by change detection go through monitor.detect_changes.
    """
    result = mon.create_assessment(
        target_id=body.target_id,
        tenant_id=body.tenant_id,
        org_id=body.org_id,
        assessment_type=body.assessment_type,
        reason=body.reason,
    )

    audit_logger.log(
        action="assessment_triggered",
        user_id=user["id"],
        user_email=user.get("email", ""),
        resource_type="assessment",
        resource_id=result["id"],
        new_value={"target_id": body.target_id, "score": result["score"]},
        ip_address=request.client.host if request.client else "",
        tenant_id=body.tenant_id,
    )

    return result


# ── Posture Score ──────────────────────────────────────────────────

@router.get("/posture/{org_id}")
async def get_posture(
    org_id: str,
    request: Request,
    target_id: str | None = None,
    user: dict = Depends(require_read_access()),
):
    """Get posture score for an organization (and optionally a target)."""
    posture = mon.get_posture(org_id, target_id)
    if not posture:
        return {
            "org_id": org_id,
            "target_id": target_id,
            "overall_score": 0,
            "level": "UNASSESSED",
            "assessment_count": 0,
            "finding_count": 0,
            "critical_count": 0,
            "high_count": 0,
            "medium_count": 0,
            "low_count": 0,
            "last_assessment_at": None,
            "trend": "stable",
        }
    return dict(posture)


# ── Schedules ──────────────────────────────────────────────────────

@router.get("/schedules")
async def list_schedules(
    request: Request,
    tenant_id: str | None = None,
    org_id: str | None = None,
    target_id: str | None = None,
    user: dict = Depends(require_read_access()),
):
    """List monitoring schedules."""
    schedules = sched.list_schedules(
        tenant_id=tenant_id, org_id=org_id, target_id=target_id
    )
    return {"schedules": schedules, "total": len(schedules)}


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleCreate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Create a monitoring schedule."""
    result = sched.create_schedule(
        target_id=body.target_id,
        tenant_id=body.tenant_id,
        org_id=body.org_id,
        name=body.name,
        frequency=body.frequency,
        cron_expression=body.cron_expression or "",
        is_active=body.is_active,
    )
    return result


@router.put("/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    body: dict,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Update a monitoring schedule."""
    result = sched.update_schedule(schedule_id, **body)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found",
        )
    return result


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: str,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Delete a monitoring schedule."""
    if not sched.delete_schedule(schedule_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule not found",
        )


# ── Webhooks ───────────────────────────────────────────────────────

@router.post("/webhooks", status_code=status.HTTP_201_CREATED)
async def register_webhook(
    body: WebhookCreate,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Register a webhook for notifications."""
    mon._ensure_monitoring_tables()

    import uuid as _uuid
    wh_id = str(_uuid.uuid4())

    mon.database.db_pool.execute(
        """INSERT INTO webhook_configs
           (id, tenant_id, org_id, name, url, events, is_active)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (wh_id, body.tenant_id, body.org_id, body.name, body.url,
         json.dumps(body.events), int(body.is_active)),
    )

    created = mon.database.db_pool.fetch_one(
        "SELECT * FROM webhook_configs WHERE id = ?", (wh_id,)
    )

    audit_logger.log(
        action="webhook_registered",
        user_id=user["id"],
        user_email=user.get("email", ""),
        resource_type="webhook_config",
        resource_id=wh_id,
        new_value={"name": body.name, "url": body.url, "events": body.events},
        ip_address=request.client.host if request.client else "",
        tenant_id=body.tenant_id,
    )

    return dict(created)


@router.get("/webhooks")
async def list_webhooks(
    request: Request,
    tenant_id: str | None = None,
    org_id: str | None = None,
    user: dict = Depends(require_read_access()),
):
    """List registered webhooks."""
    mon._ensure_monitoring_tables()
    conditions = []
    params = []
    if tenant_id:
        conditions.append("tenant_id = ?")
        params.append(tenant_id)
    if org_id:
        conditions.append("org_id = ?")
        params.append(org_id)
    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    webhooks = mon.database.db_pool.fetch_all(
        f"SELECT * FROM webhook_configs {where} ORDER BY created_at DESC",
        tuple(params),
    )
    return {"webhooks": [dict(w) for w in webhooks], "total": len(webhooks)}


@router.get("/webhooks/{webhook_id}/deliveries")
async def get_webhook_deliveries(
    webhook_id: str,
    request: Request,
    limit: int = 50,
    user: dict = Depends(require_read_access()),
):
    """Get delivery history for a webhook."""
    deliveries = mon.get_webhook_deliveries(webhook_id, limit)
    return {"deliveries": deliveries, "total": len(deliveries)}
