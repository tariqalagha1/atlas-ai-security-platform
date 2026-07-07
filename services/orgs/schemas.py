"""Pydantic schemas for Organization Service."""

import json
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ── Organization Schemas ──────────────────────────────────────────


class OrgCreate(BaseModel):
    """Request body for creating an organization."""

    name: str = Field(..., min_length=1, max_length=128)
    slug: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")


class OrgUpdate(BaseModel):
    """Request body for updating an organization."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    slug: Optional[str] = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")


class AddMemberRequest(BaseModel):
    """Request body for adding a member to an organization."""

    user_id: str
    role: str = Field(default="member", pattern=r"^(member|admin|owner)$")


class MemberResponse(BaseModel):
    """Organization member data."""

    user_id: str
    org_id: str
    role: str
    joined_at: str


class OrgResponse(BaseModel):
    """Organization data returned in responses."""

    id: str
    name: str
    slug: str
    owner_id: str
    is_active: bool
    created_at: str
    updated_at: str


class OrgDetailResponse(OrgResponse):
    """Organization with members."""

    members: list[MemberResponse] = []


class OrgListResponse(BaseModel):
    """List of organizations."""

    orgs: list[OrgResponse]
    total: int


class MemberListResponse(BaseModel):
    """List of members."""

    members: list[MemberResponse]
    total: int


# ── Tenant Schemas ────────────────────────────────────────────────


class TenantCreate(BaseModel):
    """Request body for creating a tenant."""

    name: str = Field(..., min_length=1, max_length=128)
    slug: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    api_key_namespace: str = Field(default="", max_length=256)


class TenantUpdate(BaseModel):
    """Request body for updating a tenant."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    slug: Optional[str] = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    api_key_namespace: Optional[str] = Field(default=None, max_length=256)
    is_active: Optional[bool] = None


class TenantResponse(BaseModel):
    """Tenant data returned in responses."""

    id: str
    org_id: str
    name: str
    slug: str
    api_key_namespace: str
    is_active: bool
    created_at: str
    updated_at: str


class TenantListResponse(BaseModel):
    """List of tenants."""

    tenants: list[TenantResponse]
    total: int


# ── AI Inventory (Target) Schemas ─────────────────────────────────


class TargetStatus(str, Enum):
    """Lifecycle states for AI targets."""

    REGISTERED = "REGISTERED"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


# Valid transitions
VALID_TRANSITIONS: dict[TargetStatus, list[TargetStatus]] = {
    TargetStatus.REGISTERED: [TargetStatus.ACTIVE, TargetStatus.ARCHIVED],
    TargetStatus.ACTIVE: [TargetStatus.ARCHIVED],
    TargetStatus.ARCHIVED: [],  # terminal state
}

# AIE Taxonomy types (for auto-classification)
AIE_TYPE_CLASSIFICATION: dict[str, str] = {
    "llm": "GENERATIVE_AI",
    "chatbot": "GENERATIVE_AI",
    "text-generation": "GENERATIVE_AI",
    "image-generation": "GENERATIVE_AI",
    "code-generation": "GENERATIVE_AI",
    "speech-to-text": "SPEECH_AI",
    "text-to-speech": "SPEECH_AI",
    "translation": "NLP",
    "sentiment-analysis": "NLP",
    "entity-extraction": "NLP",
    "text-classification": "NLP",
    "object-detection": "COMPUTER_VISION",
    "image-classification": "COMPUTER_VISION",
    "face-recognition": "COMPUTER_VISION",
    "ocr": "COMPUTER_VISION",
    "anomaly-detection": "ANALYTICS_AI",
    "forecasting": "ANALYTICS_AI",
    "recommendation": "ANALYTICS_AI",
    "clustering": "ANALYTICS_AI",
    "embeddings": "DATA_AI",
    "vector-search": "DATA_AI",
}


class TargetCreate(BaseModel):
    """Request body for registering an AI target."""

    name: str = Field(..., min_length=1, max_length=256)
    type: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(default="", max_length=256)
    endpoint_url: str = Field(default="", max_length=1024)
    capabilities: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=4096)
    tags: list[str] = Field(default_factory=list)


class TargetUpdate(BaseModel):
    """Request body for updating an AI target."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=256)
    type: Optional[str] = Field(default=None, min_length=1, max_length=128)
    provider: Optional[str] = Field(default=None, max_length=256)
    endpoint_url: Optional[str] = Field(default=None, max_length=1024)
    capabilities: Optional[list[str]] = None
    description: Optional[str] = Field(default=None, max_length=4096)
    tags: Optional[list[str]] = None


class TargetStatusUpdate(BaseModel):
    """Request body for updating a target's lifecycle status."""

    status: TargetStatus


class TargetResponse(BaseModel):
    """AI target data returned in responses."""

    id: str
    tenant_id: str
    org_id: str
    name: str
    type: str
    provider: str
    endpoint_url: str
    capabilities: list[str] = []
    description: str
    tags: list[str] = []
    classification: str
    status: str
    created_by: str
    created_at: str
    updated_at: str


class TargetListResponse(BaseModel):
    """List of AI targets."""

    targets: list[TargetResponse]
    total: int
    page: int = 1
    page_size: int = 20


# ── Helper Functions ──────────────────────────────────────────────


def classify_target_type(target_type: str) -> str:
    """Auto-map a target type to its AIE taxonomy classification."""
    return AIE_TYPE_CLASSIFICATION.get(target_type.lower(), "OTHER")


def serialize_list(lst: list[str] | None) -> str:
    """Serialize a list of strings to a JSON string for DB storage."""
    return json.dumps(lst or [])


def deserialize_list(raw: str | None) -> list[str]:
    """Deserialize a JSON string to a list of strings."""
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


def is_valid_transition(current: str, target: str) -> bool:
    """Check if a status transition is valid."""
    try:
        cur = TargetStatus(current)
        tgt = TargetStatus(target)
        return tgt in VALID_TRANSITIONS.get(cur, [])
    except ValueError:
        return False


def allowed_transitions(status: str) -> list[str]:
    """Get the list of allowed next states for a given status."""
    try:
        cur = TargetStatus(status)
        return [s.value for s in VALID_TRANSITIONS.get(cur, [])]
    except ValueError:
        return []
