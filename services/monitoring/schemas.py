"""Pydantic schemas for Monitoring Service."""

from typing import Optional
from pydantic import BaseModel, Field


class ConfigHashCreate(BaseModel):
    """Request to store a baseline config hash for a target."""
    target_id: str = Field(..., min_length=1)
    config_snapshot: dict = Field(..., description="The target configuration snapshot to hash")
    tenant_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)


class ConfigHashResponse(BaseModel):
    """Stored config hash baseline for a target."""
    id: str
    target_id: str
    tenant_id: str
    org_id: str
    hash_sha256: str
    config_snapshot: str  # JSON string
    is_baseline: bool
    created_at: str
    updated_at: str


class ChangeDetectionResult(BaseModel):
    """Result of comparing current config to baseline."""
    target_id: str
    tenant_id: str
    org_id: str
    has_changed: bool
    current_hash: str
    baseline_hash: Optional[str] = None
    changed_fields: list[str] = Field(default_factory=list)
    assessment_triggered: bool = False
    assessment_id: Optional[str] = None
    message: str = ""


class ScheduleCreate(BaseModel):
    """Request to create a monitoring schedule."""
    target_id: str = Field(..., min_length=1)
    tenant_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=256)
    frequency: str = Field(
        default="daily",
        pattern=r"^(daily|weekly|monthly|hourly)$",
    )
    cron_expression: Optional[str] = Field(
        default=None,
        description="Optional custom cron expression (overrides frequency)",
    )
    is_active: bool = True


class ScheduleResponse(BaseModel):
    """Monitoring schedule record."""
    id: str
    target_id: str
    tenant_id: str
    org_id: str
    name: str
    frequency: str
    cron_expression: str
    is_active: bool
    last_run_at: Optional[str] = None
    next_run_at: Optional[str] = None
    created_at: str
    updated_at: str


class AssessmentTriggerRequest(BaseModel):
    """Request to trigger an assessment for a target."""
    target_id: str = Field(..., min_length=1)
    tenant_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)
    assessment_type: str = Field(default="security-decision-tree")
    reason: str = Field(default="manual_trigger")


class AssessmentResponse(BaseModel):
    """Assessment result from SDT stub."""
    id: str
    target_id: str
    tenant_id: str
    org_id: str
    status: str
    score: int
    level: str
    findings: list[dict]
    recommendations: list[str]
    created_at: str
    completed_at: Optional[str] = None


class PostureSummary(BaseModel):
    """Posture score summary for a target or org."""
    target_id: Optional[str] = None
    org_id: Optional[str] = None
    overall_score: int
    level: str
    assessment_count: int
    finding_count: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    last_assessment_at: Optional[str] = None
    trend: str = "stable"  # improving, declining, stable


class WebhookConfig(BaseModel):
    """Webhook notification configuration."""
    id: str
    tenant_id: str
    org_id: str
    name: str
    url: str
    events: list[str]
    is_active: bool
    created_at: str


class WebhookCreate(BaseModel):
    """Request to register a webhook."""
    tenant_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=256)
    url: str = Field(..., min_length=1, max_length=2048)
    events: list[str] = Field(
        default_factory=lambda: ["assessment.completed", "finding.critical", "certification.issued"]
    )
    is_active: bool = True


class MonitorRunRequest(BaseModel):
    """Request to run a monitoring check."""
    target_id: Optional[str] = None
    tenant_id: Optional[str] = None
    org_id: Optional[str] = None
    force_reassessment: bool = False


class MonitorRunResponse(BaseModel):
    """Response from a monitoring run."""
    targets_checked: int
    changes_detected: int
    assessments_triggered: int
    results: list[ChangeDetectionResult]
    run_at: str
