"""Security Intelligence Service route handlers.

Endpoints:
    GET  /orgs/{org_id}/posture          — Posture score (0-100, grade A-F)
    GET  /orgs/{org_id}/risk             — Risk analytics
    GET  /orgs/{org_id}/recommendations  — Prioritized remediation actions
    GET  /orgs/{org_id}/trends           — Posture trend, findings velocity, remediation rate
    GET  /orgs/{org_id}/targets/{tid}/assessment — Target assessment status
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Query

from packages.shared.rbac import require_read_access

from .engine import (
    calculate_posture,
    calculate_risk,
    get_recommendations,
    get_target_assessment_status,
    get_trends,
)

router = APIRouter(prefix="/orgs", tags=["security"])


@router.get("/{org_id}/posture")
async def posture_score(
    org_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Calculate the security posture score for an organization.

    Returns a 0-100 score with A+-F letter grade based on:
        - Assessment coverage (25%)
        - Findings severity (30%)
        - Certification status (15%)
        - Remediation progress (20%)
        - Change frequency / stability (10%)
    """
    result = calculate_posture(org_id)
    return result


@router.get("/{org_id}/risk")
async def risk_analytics(
    org_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get aggregated risk analytics for all targets in an organization.

    Returns severity-weighted risk score, findings breakdown by severity,
    risk by target type, and top risky targets.
    """
    result = calculate_risk(org_id)
    return result


@router.get("/{org_id}/recommendations")
async def recommendations(
    org_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
    limit: int = Query(default=10, ge=1, le=100),
):
    """Get prioritized remediation recommendations.

    Returns top remediation actions sorted by severity (CRITICAL first).
    """
    result = get_recommendations(org_id, limit=limit)
    return result


@router.get("/{org_id}/trends")
async def trends(
    org_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
    days: int = Query(default=30, ge=7, le=365),
):
    """Get trend data including posture over time, findings velocity,
    and remediation rate.
    """
    result = get_trends(org_id, days=days)
    return result


@router.get("/{org_id}/targets/{target_id}/assessment")
async def target_assessment(
    org_id: str,
    target_id: str,
    request: Request,
    user: dict = Depends(require_read_access()),
):
    """Get assessment status for a specific target within an organization."""
    result = get_target_assessment_status(target_id, org_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Target not found")
    return result
