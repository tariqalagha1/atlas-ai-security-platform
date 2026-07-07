"""API Service — Pydantic schemas.

Models for public REST API requests and responses.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── API Key ──────────────────────────────────────────────────────


class ApiKeyTier(str, Enum):
    """Tier for API key rate limiting."""
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class ApiKeyCreateRequest(BaseModel):
    """Request to create a new API key."""
    name: str = Field(..., min_length=1, max_length=256, description="Display name for this key")
    tier: ApiKeyTier = Field(default=ApiKeyTier.FREE, description="Rate limit tier")
    org_id: str = Field(..., min_length=1, description="Owning organization ID")
    expires_in_days: int = Field(default=365, ge=1, le=3650, description="Days until expiration")


class ApiKeyResponse(BaseModel):
    """API key returned in responses (key shown once at creation)."""
    id: str
    name: str
    key_prefix: str  # First 8 chars of the key
    tier: ApiKeyTier
    org_id: str
    is_active: bool
    created_at: str
    expires_at: str
    last_used_at: Optional[str] = None


class ApiKeyCreateResponse(BaseModel):
    """Response when creating a new API key — full key shown once."""
    api_key: ApiKeyResponse
    secret: str  # Full key, shown only once


class ApiKeyListResponse(BaseModel):
    """List of API keys."""
    api_keys: list[ApiKeyResponse]
    total: int


# ── Rate Limit Info ──────────────────────────────────────────────


class RateLimitInfo(BaseModel):
    """Current rate limit status for the API key."""
    tier: ApiKeyTier
    limit_per_minute: int
    remaining: int
    reset_at: str


# ── Targets ──────────────────────────────────────────────────────


class TargetType(str, Enum):
    """Types of AI system targets."""
    HOST = "host"
    IP_RANGE = "ip_range"
    DOMAIN = "domain"
    CLOUD_ACCOUNT = "cloud_account"
    KUBERNETES_CLUSTER = "kubernetes_cluster"
    API_ENDPOINT = "api_endpoint"
    REPOSITORY = "repository"
    CUSTOM = "custom"


class TargetStatus(str, Enum):
    """Target lifecycle status."""
    REGISTERED = "REGISTERED"
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"
    ERROR = "ERROR"


class PublicTargetCreate(BaseModel):
    """Request body for creating a target via public API."""
    name: str = Field(..., min_length=1, max_length=256)
    type: TargetType = Field(default=TargetType.API_ENDPOINT)
    provider: str = Field(default="", max_length=128)
    endpoint_url: str = Field(default="", max_length=2048)
    capabilities: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=4096)
    tags: list[str] = Field(default_factory=list)
    classification: str = Field(default="", max_length=64)


class PublicTargetResponse(BaseModel):
    """Target returned in public API responses."""
    id: str
    name: str
    type: str
    provider: str
    endpoint_url: str
    capabilities: list
    description: str
    tags: list
    classification: str
    status: str
    created_at: str
    updated_at: str


class PublicTargetListResponse(BaseModel):
    """List of targets."""
    targets: list[PublicTargetResponse]
    total: int


# ── Assessments ──────────────────────────────────────────────────


class AssessmentStatusEnum(str, Enum):
    """Assessment lifecycle status."""
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    CERTIFIED = "CERTIFIED"
    FAILED = "FAILED"


class PublicAssessmentCreate(BaseModel):
    """Request body for triggering an assessment via public API."""
    target_id: str = Field(..., min_length=1, description="Target AI system ID")
    modules: Optional[list[str]] = Field(default=None, description="Specific modules to run")
    notes: Optional[str] = Field(default=None, max_length=2048)
    priority: int = Field(default=5, ge=1, le=10)


class PublicAssessmentResponse(BaseModel):
    """Assessment returned in public API responses."""
    id: str
    mission_id: str
    target_id: str
    org_id: str
    status: str
    modules: list
    findings: list
    evidence_refs: list
    notes: str
    priority: int
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    certified_at: Optional[str] = None


class PublicAssessmentListResponse(BaseModel):
    """List of assessments."""
    assessments: list[PublicAssessmentResponse]
    total: int


# ── Evidence ─────────────────────────────────────────────────────


class EvidenceRef(BaseModel):
    """Reference to assessment evidence."""
    ref_type: str
    ref_id: str
    summary: Optional[str] = None


class EvidenceListResponse(BaseModel):
    """List of evidence references."""
    evidence: list[EvidenceRef]
    total: int


# ── Reports ──────────────────────────────────────────────────────


class ReportFormat(str, Enum):
    """Report output format."""
    JSON = "json"
    PDF = "pdf"
    HTML = "html"


class ReportResponse(BaseModel):
    """Report metadata."""
    id: str
    org_id: str
    target_id: Optional[str] = None
    format: str
    generated_at: str
    summary: dict


class ReportListResponse(BaseModel):
    """List of reports."""
    reports: list[ReportResponse]
    total: int


# ── Posture ──────────────────────────────────────────────────────


class PostureResponse(BaseModel):
    """Security posture score response."""
    org_id: str
    overall_score: int
    level: str
    assessment_count: int
    finding_count: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    last_assessment_at: Optional[str] = None
    trend: str
    target_scores: list[dict] = Field(default_factory=list)


# ── Webhooks ─────────────────────────────────────────────────────


class WebhookEvent(str, Enum):
    """Events that can trigger webhooks."""
    ASSESSMENT_COMPLETED = "assessment.completed"
    FINDING_CREATED = "finding.created"
    CERTIFICATION_ISSUED = "certification.issued"


class WebhookRegisterRequest(BaseModel):
    """Request to register a new webhook endpoint."""
    name: str = Field(..., min_length=1, max_length=256)
    url: str = Field(..., min_length=1, max_length=2048, description="HTTPS URL to POST events to")
    events: list[WebhookEvent] = Field(..., min_length=1, description="Events to subscribe to")
    secret: Optional[str] = Field(default=None, min_length=16, max_length=256,
                                   description="HMAC signing secret (auto-generated if not provided)")
    is_active: bool = Field(default=True)


class WebhookResponse(BaseModel):
    """Webhook registration response."""
    id: str
    name: str
    url: str
    events: list[str]
    is_active: bool
    last_triggered_at: Optional[str] = None
    created_at: str
    updated_at: str


class WebhookListResponse(BaseModel):
    """List of webhooks."""
    webhooks: list[WebhookResponse]
    total: int


class WebhookDeliveryResponse(BaseModel):
    """Webhook delivery status."""
    id: str
    webhook_id: str
    event_type: str
    idempotency_key: Optional[str] = None
    payload: dict
    response_status: Optional[int] = None
    status: str  # pending, success, failed
    error_message: Optional[str] = None
    attempt_count: Optional[int] = None
    created_at: str


class WebhookDeliveryListResponse(BaseModel):
    """List of webhook deliveries."""
    deliveries: list[WebhookDeliveryResponse]
    total: int


# ── SDK / OpenAPI ────────────────────────────────────────────────


class SDKResponse(BaseModel):
    """OpenAPI specification response."""
    openapi: str = "3.1.0"
    info: dict
    servers: list[dict]
    paths: dict
    components: dict


# ── Common ───────────────────────────────────────────────────────


class DeprecationNotice(BaseModel):
    """API deprecation notice."""
    endpoint: str
    deprecation_date: str
    sunset_date: str
    migration_guide: str
    message: str


class ErrorResponse(BaseModel):
    """Standard error response."""
    error: str
    detail: Optional[str] = None
    request_id: Optional[str] = None


class Pagination(BaseModel):
    """Pagination parameters."""
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


def now_iso() -> str:
    """Return current UTC time as ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()
