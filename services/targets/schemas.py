"""Pydantic schemas for Targets (AI Systems) Service."""

from typing import Optional

from pydantic import BaseModel, Field


class TargetCreate(BaseModel):
    """Request body for registering a new AI system target."""

    name: str = Field(..., min_length=1, max_length=256)
    type: str = Field(
        default="api_endpoint",
        pattern=r"^(host|ip_range|domain|cloud_account|kubernetes_cluster|api_endpoint|repository|custom)$",
    )
    provider: str = Field(default="", max_length=128)
    endpoint_url: str = Field(default="", max_length=2048)
    capabilities: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=4096)
    tags: list[str] = Field(default_factory=list)
    classification: str = Field(default="", max_length=64)
    tenant_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)


class TargetUpdate(BaseModel):
    """Request body for updating an AI system target."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=256)
    type: Optional[str] = Field(
        default=None,
        pattern=r"^(host|ip_range|domain|cloud_account|kubernetes_cluster|api_endpoint|repository|custom)$",
    )
    provider: Optional[str] = Field(default=None, max_length=128)
    endpoint_url: Optional[str] = Field(default=None, max_length=2048)
    capabilities: Optional[list[str]] = None
    description: Optional[str] = Field(default=None, max_length=4096)
    tags: Optional[list[str]] = None
    classification: Optional[str] = Field(default=None, max_length=64)
    status: Optional[str] = Field(
        default=None,
        pattern=r"^(REGISTERED|ACTIVE|INACTIVE|ARCHIVED|ERROR)$",
    )


class TargetResponse(BaseModel):
    """AI system target data returned in responses."""

    id: str
    tenant_id: str
    org_id: str
    name: str
    type: str
    provider: str
    endpoint_url: str
    capabilities: str  # JSON string from SQLite
    description: str
    tags: str  # JSON string from SQLite
    classification: str
    status: str
    created_by: str
    created_at: str
    updated_at: str


class TargetSearchRequest(BaseModel):
    """Search/filter parameters for targets."""

    query: Optional[str] = Field(default=None, max_length=256)
    type: Optional[str] = None
    status: Optional[str] = None
    tags: Optional[list[str]] = None
    tenant_id: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class TargetListResponse(BaseModel):
    """List of targets."""

    targets: list[TargetResponse]
    total: int


class TargetArchiveRequest(BaseModel):
    """Request to archive a target."""

    reason: str = Field(default="", max_length=1024)
