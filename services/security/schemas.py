"""Pydantic schemas for the Security Intelligence Service."""

from typing import Optional
from pydantic import BaseModel, Field


class PostureScore(BaseModel):
    """Organization security posture score (0-100) with grade."""

    org_id: str
    score: int = Field(ge=0, le=100)
    grade: str  # A+, A, B, C, D, F
    assessment_coverage_pct: float  # % of targets assessed
    findings_severity_avg: float  # average severity score
    certification_count: int  # number of certifications held
    remediation_rate_pct: float  # % of recs addressed
    change_frequency_score: float  # 0-1 stability indicator
    trend: str  # improving, stable, declining
    last_calculated: str


class PostureTrend(BaseModel):
    """Trend data point for posture over time."""

    date: str
    score: int
    grade: str


class RiskAnalytics(BaseModel):
    """Aggregated risk score with breakdown."""

    org_id: str
    overall_risk_score: float  # severity-weighted, 0-100
    risk_level: str  # CRITICAL, HIGH, MEDIUM, LOW
    critical_findings: int
    high_findings: int
    medium_findings: int
    low_findings: int
    risk_by_type: dict[str, float]  # type -> risk score
    risk_by_target: list[dict]  # top risky targets
    last_calculated: str


class Recommendation(BaseModel):
    """Remediation recommendation."""

    id: str
    title: str
    description: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    target_id: str
    target_name: str
    status: str  # open, in_progress, resolved
    created_at: str


class RecommendationList(BaseModel):
    """List of recommendations."""

    org_id: str
    recommendations: list[Recommendation]
    total: int
    open_count: int
    critical_count: int


class FindingsVelocity(BaseModel):
    """Findings creation and resolution velocity."""

    org_id: str
    period_days: int
    findings_opened: int
    findings_closed: int
    net_change: int
    daily_data: list[dict]  # {date, opened, closed, net}


class RemediationRate(BaseModel):
    """Remediation progress rate."""

    org_id: str
    total_recommendations: int
    resolved: int
    in_progress: int
    open: int
    resolution_rate_pct: float
    avg_time_to_resolve_days: float


class TrendsResponse(BaseModel):
    """Combined trend data."""

    org_id: str
    posture_trend: list[PostureTrend]
    findings_velocity: FindingsVelocity
    remediation_rate: RemediationRate


class AssessmentStatusResponse(BaseModel):
    """Assessment status for a target."""

    target_id: str
    assessment_status: str  # not_assessed, in_progress, completed
    last_assessed_at: Optional[str] = None
    score: Optional[int] = None
    findings_count: int = 0
    recommendations_count: int = 0
