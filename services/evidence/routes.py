"""Evidence Service API routes.

Endpoints:
  POST   /evidence                  — Submit evidence (with immutable chain link)
  GET    /evidence/{evidence_id}    — Retrieve evidence (with tamper verification)
  GET    /evidence                  — List evidence (filter by target_id, assessment_id, finding_id)
  POST   /evidence/verify           — Verify evidence or full chain integrity
  GET    /evidence/correlate        — Correlate evidence by finding_id
  GET    /evidence/chain/{target_id} — Get full chain for a target
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from typing import Optional

import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from packages.shared.rbac import require_read_access, require_write_access
from packages.shared.audit import audit_logger

from . import engine as eng
from .schemas import (
    EvidenceSubmitRequest,
    EvidenceVerifyRequest,
    EvidenceResponse,
    EvidenceListResponse,
    EvidenceVerificationResponse,
    FindingCorrelationResponse,
    now_iso,
)

router = APIRouter(prefix="/evidence", tags=["evidence"])


# ── Evidence Submission ───────────────────────────────────────────

@router.post("", status_code=status.HTTP_201_CREATED)
async def submit_evidence(
    body: EvidenceSubmitRequest,
    request: Request,
    user: dict = Depends(require_write_access()),
):
    """Submit a new piece of evidence to the immutable evidence chain.

    Each evidence entry is cryptographically linked to the previous entry
    via SHA-256 chain_prev_hash, creating an immutable, verifiable chain.

    The evidence is stamped with:
    - SHA-256 content hash (including chain_prev_hash for immutability)
    - HMAC-SHA256 signature for additional integrity
    - Chain-of-custody log (who submitted, when, from what source)
    """
    result = eng.submit_evidence(
        finding_id=body.finding_id,
        assessment_id=body.assessment_id,
        target_id=body.target_id,
        evidence_type=body.evidence_type,
        content=body.content,
        submitted_by=user["id"],
        submitted_by_email=user.get("email", ""),
        source=body.source,
        signature_secret=body.signature_secret,
        metadata=body.metadata,
    )

    # Log chain-of-custody access
    eng.log_custody_event(
        evidence_id=result["id"],
        action="submitted",
        user_id=user["id"],
        user_email=user.get("email", ""),
        source=body.source,
        details=f"Evidence submitted via API for finding {body.finding_id}",
    )

    audit_logger.log(
        action="evidence_submit_api",
        user_id=user["id"],
        user_email=user.get("email", ""),
        resource_type="evidence",
        resource_id=result["id"],
        new_value={
            "finding_id": body.finding_id,
            "target_id": body.target_id,
            "evidence_type": body.evidence_type.value,
            "chain_index": result["chain_index"],
        },
        ip_address=request.client.host if request.client else "",
    )

    return result


# ── Finding Correlation ───────────────────────────────────────────

@router.get("/correlate")
async def correlate_finding(
    request: Request,
    finding_id: str = Query(..., description="Finding ID to correlate evidence for"),
    verify: bool = Query(default=True, description="Verify chain integrity"),
    user: dict = Depends(require_read_access()),
):
    """Retrieve all evidence linked to a specific finding.

    Returns all evidence entries associated with the given finding_id,
    along with a chain integrity assessment:
    - "intact": all evidence entries pass verification
    - "partial": some entries fail verification
    - "broken": all entries fail verification
    """
    result = eng.correlate_finding(finding_id, verify=verify)

    audit_logger.log(
        action="evidence_correlate",
        user_id=user["id"],
        user_email=user.get("email", ""),
        resource_type="finding",
        resource_id=finding_id,
        new_value={
            "evidence_count": result["total"],
            "chain_integrity": result["chain_integrity"],
        },
        ip_address=request.client.host if request.client else "",
    )

    return result


# ── Chain Verification ────────────────────────────────────────────

@router.get("/chain/{target_id}")
async def verify_chain(
    target_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Verify the entire evidence chain for a target.

    Walks the chain from index 0 verifying each link:
    - Each entry's chain_prev_hash must match the previous entry's hash
    - Each entry's content hash must be valid

    Returns a report showing where the chain breaks (if anywhere).
    """
    result = eng.verify_evidence_chain(target_id)
    return result


# ── Evidence Retrieval ────────────────────────────────────────────

@router.get("/{evidence_id}")
async def get_evidence(
    evidence_id: str,
    request: Request,
    verify: bool = Query(default=True, description="Verify integrity on retrieval"),
    user: dict = Depends(require_read_access()),
):
    """Retrieve a single evidence record with optional tamper detection.

    When verify=True (default), the SHA-256 hash is recalculated and
    compared to the stored hash. The response includes `verified` and
    `tampered` flags.

    A chain-of-custody event is logged for every access.
    """
    result = eng.get_evidence(evidence_id, verify=verify)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found",
        )

    # Log custody access event, then re-read to include it in the response
    eng.log_custody_event(
        evidence_id=evidence_id,
        action="accessed",
        user_id=user["id"],
        user_email=user.get("email", ""),
        source="api",
        details="Evidence retrieved via API",
    )

    # Re-read to include the custody event just logged
    result = eng.get_evidence(evidence_id, verify=verify)
    return result


@router.get("")
async def list_evidence(
    request: Request,
    target_id: Optional[str] = Query(default=None, description="Filter by target ID"),
    assessment_id: Optional[str] = Query(default=None, description="Filter by assessment ID"),
    finding_id: Optional[str] = Query(default=None, description="Filter by finding ID"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    verify: bool = Query(default=True, description="Verify integrity of each entry"),
    user: dict = Depends(require_read_access()),
):
    """List evidence entries with optional filters.

    Supports filtering by target_id, assessment_id, and finding_id.
    Results are ordered by chain_index (ascending) then created_at (descending).
    Each entry includes tamper verification when verify=True.
    """
    result = eng.list_evidence(
        target_id=target_id,
        assessment_id=assessment_id,
        finding_id=finding_id,
        limit=limit,
        offset=offset,
        verify=verify,
    )

    return result


# ── Integrity Verification ────────────────────────────────────────

@router.post("/verify")
async def verify_evidence(
    body: EvidenceVerifyRequest,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Verify the integrity of a single evidence entry or a full target chain.

    Set evidence_id to verify a single entry.
    Set target_id (via query param) to verify the full chain.
    """
    result = eng.verify_evidence_integrity(body.evidence_id)

    # Log custody verification event
    eng.log_custody_event(
        evidence_id=body.evidence_id,
        action="verified",
        user_id=user["id"],
        user_email=user.get("email", ""),
        source="api",
        details=f"Integrity verification: {'valid' if result['valid'] else 'INVALID'}",
    )

    return result



