"""Assessment Execution Service — Pydantic schemas.

UAE-compatible assessment record with mission-scoped findings.
"""

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ── UAE Module Constants ─────────────────────────────────────────

class AssessmentModule(str, Enum):
    """UAE AIE capability mapping — assessment modules."""
    SD_PTI = "SD-PTI"       # Prompt & Training Integrity
    SD_RAG = "SD-RAG"       # Retrieval Augmented Generation Security
    SD_ARC = "SD-ARC"       # Architecture & Configuration Review
    SD_DATA = "SD-DATA"     # Data Pipeline Security
    SD_API = "SD-API"       # API & Integration Security
    SD_IDM = "SD-IDM"       # Identity & Access Management
    SD_MON = "SD-MON"       # Monitoring & Observability
    SD_RES = "SD-RES"       # Resilience & Availability


class AssessmentStatus(str, Enum):
    """Lifecycle states of an assessment mission."""
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    CERTIFIED = "CERTIFIED"
    FAILED = "FAILED"


class FindingSeverity(str, Enum):
    """Severity of a finding."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class EvidenceLevel(str, Enum):
    """Confidence level of evidence supporting a finding."""
    CONFIRMED = "CONFIRMED"
    LIKELY = "LIKELY"
    POSSIBLE = "POSSIBLE"
    INCONCLUSIVE = "INCONCLUSIVE"


# ── Allowed status transitions ──────────────────────────────────

ALLOWED_TRANSITIONS: dict[AssessmentStatus, set[AssessmentStatus]] = {
    AssessmentStatus.QUEUED:    {AssessmentStatus.RUNNING, AssessmentStatus.FAILED},
    AssessmentStatus.RUNNING:   {AssessmentStatus.COMPLETED, AssessmentStatus.FAILED},
    AssessmentStatus.COMPLETED: {AssessmentStatus.CERTIFIED, AssessmentStatus.FAILED},
    AssessmentStatus.CERTIFIED: set(),                       # terminal
    AssessmentStatus.FAILED:    set(),                       # terminal
}


def is_valid_transition(from_status: AssessmentStatus, to_status: AssessmentStatus) -> bool:
    """Check whether a status transition is allowed."""
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


# ── Finding Schema ──────────────────────────────────────────────

class AssessmentFinding(BaseModel):
    """A single security finding produced by an assessment module."""
    module: AssessmentModule = Field(
        ...,
        description="UAE assessment module that produced this finding"
    )
    severity: FindingSeverity = Field(
        ...,
        description="Severity level of the finding"
    )
    threat_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Z]{2,4}-\d{3,6}$",
        description="Structured threat identifier (e.g. PTI-001, RAG-042)"
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=256,
        description="Short human-readable title"
    )
    description: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Detailed description of the finding"
    )
    evidence_level: EvidenceLevel = Field(
        ...,
        description="Confidence level of supporting evidence"
    )
    remediation: Optional[str] = Field(
        default=None,
        max_length=4096,
        description="Suggested remediation steps"
    )

    @field_validator("threat_id")
    @classmethod
    def validate_threat_id_format(cls, v: str) -> str:
        """Validate the threat_id convention: PREFIX-NNN."""
        prefix, _, num = v.partition("-")
        if not prefix.isalpha() or not prefix.isupper():
            raise ValueError("threat_id must start with uppercase alpha prefix (e.g. PTI, RAG)")
        if not num.isdigit():
            raise ValueError("threat_id must end with digits (e.g. 001)")
        return v


# ── Evidence Reference ──────────────────────────────────────────

class EvidenceRef(BaseModel):
    """Reference to external evidence collected during assessment."""
    ref_type: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Type of evidence (e.g. LOG_EXCERPT, API_RESPONSE, SPLUNK_QUERY)"
    )
    ref_id: str = Field(
        ...,
        min_length=1,
        max_length=256,
        description="External identifier for the evidence artifact"
    )
    summary: Optional[str] = Field(
        default=None,
        max_length=1024,
        description="Brief summary of what this evidence demonstrates"
    )


# ── Assessment Request / Response Schemas ───────────────────────

class TriggerAssessmentRequest(BaseModel):
    """Request body to trigger a new assessment against a target."""
    modules: Optional[list[AssessmentModule]] = Field(
        default=None,
        description="Specific modules to run (default: all applicable modules)"
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=2048,
        description="Free-form notes about this assessment run"
    )
    priority: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Priority of this assessment (1=highest, 10=lowest)"
    )


class AssessmentResponse(BaseModel):
    """Assessment record returned in API responses."""
    id: str
    mission_id: str
    target_id: str
    org_id: str
    status: AssessmentStatus
    modules: list[str]      # serialised from JSON in DB
    findings: list[dict]    # serialized from JSON in DB
    evidence_refs: list[dict]
    notes: str
    priority: int
    created_by: str
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    certified_at: Optional[str] = None


class AssessmentListResponse(BaseModel):
    """List of assessment records."""
    assessments: list[AssessmentResponse]
    total: int


class AssessmentStatusUpdate(BaseModel):
    """Request body to update an assessment's status."""
    status: AssessmentStatus
    reason: Optional[str] = Field(default=None, max_length=1024)


class AssessmentFindingsUpdate(BaseModel):
    """Request body to attach findings to an assessment."""
    findings: list[AssessmentFinding] = Field(..., min_length=1)
    evidence_refs: Optional[list[EvidenceRef]] = None


# ── Helpers ─────────────────────────────────────────────────────

def serialize_modules(modules: list[str]) -> str:
    return json.dumps(modules)


def deserialize_modules(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def serialize_findings(findings: list[dict]) -> str:
    return json.dumps(findings, default=str)


def deserialize_findings(raw: str) -> list[dict]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def serialize_evidence_refs(refs: list[dict]) -> str:
    return json.dumps(refs, default=str)


def deserialize_evidence_refs(raw: str) -> list[dict]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def now_iso() -> str:
    """Return current UTC time as ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()
