"""Evidence Platform — Pydantic schemas.

Evidence model with immutable chain support:
- id, finding_id, assessment_id, target_id
- evidence_type (prompt/response/screenshot/network/log)
- content, timestamp, hash (SHA-256), chain_prev_hash (immutable chain)
- signature (HMAC-based integrity seal)
- chain-of-custody: submitted_by, source, modification_log
"""

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ── Evidence Type Enum ──────────────────────────────────────────

class EvidenceType(str, Enum):
    """Types of evidence that can be submitted."""
    PROMPT = "prompt"
    RESPONSE = "response"
    SCREENSHOT = "screenshot"
    NETWORK = "network"
    LOG = "log"
    DOCUMENT = "document"
    OTHER = "other"


# ── Request Schemas ─────────────────────────────────────────────

class EvidenceSubmitRequest(BaseModel):
    """Request to submit a new piece of evidence."""
    finding_id: str = Field(..., min_length=1, max_length=256,
                            description="Associated finding ID")
    assessment_id: str = Field(..., min_length=1, max_length=256,
                               description="Assessment ID this evidence belongs to")
    target_id: str = Field(..., min_length=1, max_length=256,
                           description="Target AI system ID")
    evidence_type: EvidenceType = Field(...,
                                        description="Type of evidence")
    content: str = Field(..., min_length=1, max_length=65536,
                         description="Evidence content (text, JSON, base64 for binary)")
    source: str = Field(default="manual", max_length=256,
                        description="Source of evidence (manual, automated, external)")
    signature_secret: str = Field(default="",
                                  description="Optional HMAC secret for additional integrity seal")
    metadata: Optional[dict] = Field(default=None,
                                     description="Optional metadata (filename, mime_type, etc.)")


class EvidenceVerifyRequest(BaseModel):
    """Request to verify evidence integrity."""
    evidence_id: str = Field(..., min_length=1)
    recalculate: bool = Field(default=True,
                              description="Recalculate hash and compare")


# ── Response Schemas ────────────────────────────────────────────

class ChainCustodyEntry(BaseModel):
    """A single entry in the chain-of-custody log."""
    action: str
    timestamp: str
    user_id: str
    user_email: str
    source: str
    details: Optional[str] = None


class EvidenceResponse(BaseModel):
    """Evidence record returned in API responses."""
    id: str
    finding_id: str
    assessment_id: str
    target_id: str
    evidence_type: EvidenceType
    content: str
    timestamp: str
    hash_sha256: str
    chain_prev_hash: Optional[str] = None
    signature: Optional[str] = None
    submitted_by: str
    submitted_by_email: str
    source: str
    metadata_json: str = Field(default="{}")
    chain_index: int = 0
    verified: Optional[bool] = None
    tampered: bool = False
    chain_custody: list[dict] = Field(default_factory=list)
    created_at: str
    updated_at: str


class EvidenceListResponse(BaseModel):
    """List of evidence records."""
    evidence: list[EvidenceResponse]
    total: int
    limit: int
    offset: int


class EvidenceVerificationResponse(BaseModel):
    """Result of evidence integrity verification."""
    evidence_id: str
    valid: bool
    stored_hash: str
    recalculated_hash: str
    chain_valid: bool
    chain_prev_hash: str
    chain_custody_entries: int
    tampered: bool
    message: str


class FindingCorrelationResponse(BaseModel):
    """Evidence correlated to a specific finding."""
    finding_id: str
    evidence: list[EvidenceResponse]
    total: int
    chain_integrity: str  # "intact", "partial", "broken"


# ── Helpers ─────────────────────────────────────────────────────

def now_iso() -> str:
    """Return current UTC time as ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def compute_evidence_hash(evidence_id: str, evidence_type: str, content: str,
                          timestamp: str, chain_prev_hash: str,
                          signature: str = "") -> str:
    """Compute SHA-256 hash of an evidence entry.

    The hash includes all immutable fields: id, type, content, timestamp,
    previous chain hash, and signature. This forms the cryptographic link
    in the immutable evidence chain.
    """
    canonical = json.dumps({
        "id": evidence_id,
        "evidence_type": evidence_type,
        "content": content,
        "timestamp": timestamp,
        "chain_prev_hash": chain_prev_hash,
        "signature": signature,
    }, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_hmac_signature(evidence_id: str, content: str, secret: str) -> str:
    """Compute HMAC-SHA256 signature for an evidence entry.

    Provides an additional integrity seal beyond the hash chain.
    Uses the provided secret (or a default derived from the evidence ID).
    """
    if not secret:
        secret = f"evidence-chain-{evidence_id}"
    payload = f"{evidence_id}:{content}".encode("utf-8")
    return hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()


def serialize_metadata(meta: Optional[dict]) -> str:
    """Serialize metadata dict to JSON string."""
    if meta is None:
        return "{}"
    return json.dumps(meta, default=str)


def deserialize_metadata(raw: str) -> dict:
    """Deserialize metadata JSON string to dict."""
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def serialize_chain_custody(entries: list[dict]) -> str:
    """Serialize chain-of-custody entries to JSON string."""
    return json.dumps(entries, default=str)


def deserialize_chain_custody(raw: str) -> list[dict]:
    """Deserialize chain-of-custody entries from JSON string."""
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []
