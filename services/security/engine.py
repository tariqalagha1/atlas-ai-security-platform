"""Security Intelligence Engine — posture calculation, risk analytics, and recommendations.

Implements the ERS (Enterprise Risk Scoring) formulas from AISP-0001 Workstream F.

Posture Score (0-100) is a weighted composite of five dimensions:
    1. Assessment Coverage (25%): percentage of targets with completed assessments
    2. Findings Severity (30%): inverse-weighted average severity across all targets
    3. Certification Status (15%): bonus for having certifications
    4. Remediation Progress (20%): percentage of recommendations resolved
    5. Change Frequency (10%): stability indicator based on recent changes

Severity weights for findings:
    CRITICAL = 25, HIGH = 15, MEDIUM = 8, LOW = 3

Grade mapping:
    A+ : 95-100
    A  : 85-94
    B  : 70-84
    C  : 50-69
    D  : 30-49
    F  : 0-29
"""

import json
import uuid
from datetime import datetime, timedelta

from packages.shared import database as db_module

# Severity weights (higher = more impact)
SEVERITY_WEIGHTS = {
    "CRITICAL": 25,
    "HIGH": 15,
    "MEDIUM": 8,
    "LOW": 3,
}

SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# Posture component weights (must sum to 1.0)
POSTURE_WEIGHTS = {
    "assessment_coverage": 0.25,
    "findings_severity": 0.30,
    "certification_status": 0.15,
    "remediation_progress": 0.20,
    "change_frequency": 0.10,
}


def severity_to_numeric(severity: str) -> int:
    return SEVERITY_WEIGHTS.get(severity.upper(), 3)


def score_to_grade(score: int) -> str:
    if score >= 95:
        return "A+"
    elif score >= 85:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 50:
        return "C"
    elif score >= 30:
        return "D"
    else:
        return "F"


def get_org_targets(org_id: str) -> list[dict]:
    """Get all non-archived targets for an org."""
    return db_module.db_pool.fetch_all(
        "SELECT * FROM targets WHERE org_id = ? AND status != 'ARCHIVED'",
        (org_id,),
    )


def get_org_findings(org_id: str) -> list[dict]:
    """Get findings for all targets in an org."""
    targets = get_org_targets(org_id)
    if not targets:
        return []

    # Use mock findings from the assessment stub pattern
    # In production, these come from the SDT/assessment service
    findings = []
    for target in targets:
        mock_findings = _get_mock_findings_for_target(target)
        findings.extend(mock_findings)
    return findings


def _get_mock_findings_for_target(target: dict) -> list[dict]:
    """Generate mock findings for a target based on its properties.

    Uses deterministic pseudo-random based on target ID for reproducibility.
    """
    tid_hash = sum(ord(c) for c in target["id"]) % 100
    name = target["name"]
    tid = target["id"]
    target_type = target.get("type", "")

    findings = []

    # Each target type has different risk profiles
    if target_type == "agent":
        if tid_hash < 40:
            findings.append({
                "id": f"F-{tid}-001",
                "target_id": tid,
                "target_name": name,
                "severity": "HIGH",
                "title": "Agent tool permissions not scoped",
                "description": "Autonomous agent has broad tool access without proper scoping.",
            })
        if tid_hash < 70:
            findings.append({
                "id": f"F-{tid}-002",
                "target_id": tid,
                "target_name": name,
                "severity": "MEDIUM",
                "title": "Agent output not validated",
                "description": "Agent responses are passed directly to downstream systems without validation.",
            })

    if target_type == "llm":
        if tid_hash < 30:
            findings.append({
                "id": f"F-{tid}-001",
                "target_id": tid,
                "target_name": name,
                "severity": "CRITICAL",
                "title": "Prompt injection vulnerability",
                "description": "User input reaches the model without sanitization, enabling prompt injection attacks.",
            })
        if tid_hash < 60:
            findings.append({
                "id": f"F-{tid}-002",
                "target_id": tid,
                "target_name": name,
                "severity": "HIGH",
                "title": "Model output not rate-limited",
                "description": "No rate limiting on LLM completions, enabling DoS via excessive token generation.",
            })

    if target_type == "rag":
        if tid_hash < 50:
            findings.append({
                "id": f"F-{tid}-001",
                "target_id": tid,
                "target_name": name,
                "severity": "HIGH",
                "title": "Unfiltered document ingestion",
                "description": "RAG pipeline ingests documents without content filtering or validation.",
            })
        if tid_hash < 75:
            findings.append({
                "id": f"F-{tid}-002",
                "target_id": tid,
                "target_name": name,
                "severity": "MEDIUM",
                "title": "Vector DB access not authenticated",
                "description": "Vector database does not enforce authentication for queries.",
            })

    if target_type == "embedding":
        findings.append({
            "id": f"F-{tid}-001",
            "target_id": tid,
            "target_name": name,
            "severity": "MEDIUM",
            "title": "Embedding inversion risk",
            "description": "No protections against embedding inversion attacks that could reconstruct training data.",
        })

    # Common findings based on status
    status = target.get("status", "")
    if status == "ACTIVE" and tid_hash < 20:
        findings.append({
            "id": f"F-{tid}-099",
            "target_id": tid,
            "target_name": name,
            "severity": "LOW",
            "title": "No recent security assessment",
            "description": "System is active but has not been assessed in the last 90 days.",
        })

    # Capability-based findings
    capabilities = target.get("capabilities", "[]")
    if isinstance(capabilities, str):
        try:
            capabilities = json.loads(capabilities)
        except (json.JSONDecodeError, TypeError):
            capabilities = []

    for cap in capabilities:
        cap_lower = cap.lower() if isinstance(cap, str) else ""
        if "streaming" in cap_lower and tid_hash < 25:
            findings.append({
                "id": f"F-{tid}-CAP01",
                "target_id": tid,
                "target_name": name,
                "severity": "MEDIUM",
                "title": "Streaming responses not logged for audit",
                "description": "Streaming completions bypass audit logging, creating a compliance gap.",
            })
            break

    return findings


def _get_mock_recommendations(org_id: str) -> list[dict]:
    """Generate mock recommendations based on org findings."""
    findings = get_org_findings(org_id)
    recs = []
    seen_titles = set()

    for i, f in enumerate(findings):
        title = f"Remediate: {f['title']}"
        if title in seen_titles:
            continue
        seen_titles.add(title)

        # Recommendation status based on severity and some randomness
        tid_hash = sum(ord(c) for c in f["target_id"]) % 100
        if f["severity"] == "CRITICAL":
            rec_status = "open"
        elif f["severity"] == "HIGH" and tid_hash > 50:
            rec_status = "open"
        elif tid_hash > 75:
            rec_status = "resolved"
        elif tid_hash > 40:
            rec_status = "in_progress"
        else:
            rec_status = "open"

        recs.append({
            "id": f"REC-{uuid.uuid4().hex[:8]}",
            "title": title,
            "description": f"Address finding: {f['description']}",
            "severity": f["severity"],
            "target_id": f["target_id"],
            "target_name": f["target_name"],
            "status": rec_status,
            "created_at": (datetime.utcnow() - timedelta(days=tid_hash)).isoformat() + "Z",
        })

    # Sort by severity
    severity_order = {s: i for i, s in enumerate(SEVERITY_ORDER)}
    recs.sort(key=lambda r: (severity_order.get(r["severity"], 99), r["created_at"]))
    return recs


def calculate_posture(org_id: str) -> dict:
    """Calculate the security posture score for an organization.

    Returns a dict matching the PostureScore schema.
    """
    targets = get_org_targets(org_id)
    target_count = len(targets)

    # 1. Assessment Coverage (25%)
    if target_count == 0:
        coverage_pct = 0.0
    else:
        assessed = sum(1 for t in targets if t.get("assessment_status") in ("completed",))
        coverage_pct = (assessed / target_count) * 100

    # 2. Findings Severity (30%) - inverse weighted score
    findings = get_org_findings(org_id)
    if findings:
        total_weight = sum(severity_to_numeric(f["severity"]) for f in findings)
        max_weight = max(SEVERITY_WEIGHTS.values()) * len(findings) if findings else 1
        # Normalize: severity ratio (lower is better, so invert)
        severity_ratio = total_weight / max_weight if max_weight > 0 else 0
        # Convert to score: lower severity = higher score
        severity_score = 100 * (1 - severity_ratio)
    else:
        severity_score = 100.0  # No findings = perfect

    # 3. Certification Status (15%)
    certs = _get_org_certifications(org_id)
    cert_count = len(certs)
    # Each cert adds up to 25 points, starting from 0
    cert_score = min(100, cert_count * 25)

    # 4. Remediation Progress (20%)
    recs = _get_mock_recommendations(org_id)
    if recs:
        resolved = sum(1 for r in recs if r["status"] == "resolved")
        remediation_pct = (resolved / len(recs)) * 100
    else:
        remediation_pct = 100.0  # No recs = perfect

    # 5. Change Frequency / Stability (10%)
    # More recent changes = higher activity = slight penalty (too much churn is risky)
    # But no changes = stale, also a slight penalty
    recent_changes = _get_recent_change_count(org_id)
    if target_count == 0:
        change_score = 50.0  # neutral
    elif recent_changes > target_count * 2:
        change_score = 30.0  # too much churn
    elif recent_changes < target_count * 0.2:
        change_score = 60.0  # stale
    else:
        change_score = 90.0  # healthy activity

    # Composite score
    raw_score = (
        POSTURE_WEIGHTS["assessment_coverage"] * coverage_pct
        + POSTURE_WEIGHTS["findings_severity"] * severity_score
        + POSTURE_WEIGHTS["certification_status"] * cert_score
        + POSTURE_WEIGHTS["remediation_progress"] * remediation_pct
        + POSTURE_WEIGHTS["change_frequency"] * change_score
    )

    score = int(round(raw_score))
    grade = score_to_grade(score)

    # Determine trend based on score
    avg_severity = sum(severity_to_numeric(f["severity"]) for f in findings) / len(findings) if findings else 0
    if score >= 70:
        trend = "stable" if remediation_pct >= 50 else "improving"
    elif score >= 40:
        trend = "declining"
    else:
        trend = "declining"

    return {
        "org_id": org_id,
        "score": score,
        "grade": grade,
        "assessment_coverage_pct": round(coverage_pct, 1),
        "findings_severity_avg": round(avg_severity, 1),
        "certification_count": cert_count,
        "remediation_rate_pct": round(remediation_pct, 1),
        "change_frequency_score": round(change_score, 1),
        "trend": trend,
        "last_calculated": datetime.utcnow().isoformat() + "Z",
    }


def calculate_risk(org_id: str) -> dict:
    """Calculate aggregated risk analytics for an organization."""
    targets = get_org_targets(org_id)
    findings = get_org_findings(org_id)

    # Count by severity
    severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in findings:
        sev = f["severity"]
        if sev in severity_counts:
            severity_counts[sev] += 1

    # Overall risk score (severity-weighted, normalized to 0-100)
    if findings:
        total_severity_weight = sum(severity_to_numeric(f["severity"]) for f in findings)
        max_possible = len(findings) * max(SEVERITY_WEIGHTS.values())
        overall_risk = (total_severity_weight / max_possible) * 100
    else:
        overall_risk = 0

    overall_risk = round(overall_risk, 1)

    if overall_risk >= 80:
        risk_level = "CRITICAL"
    elif overall_risk >= 60:
        risk_level = "HIGH"
    elif overall_risk >= 30:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    # Risk by type
    risk_by_type: dict[str, list[float]] = {}
    for f in findings:
        target = next((t for t in targets if t["id"] == f["target_id"]), None)
        target_type = target.get("type", "unknown") if target else "unknown"
        if target_type not in risk_by_type:
            risk_by_type[target_type] = []
        risk_by_type[target_type].append(severity_to_numeric(f["severity"]))

    risk_by_type_avg = {
        k: round(sum(v) / len(v), 1) for k, v in risk_by_type.items()
    }

    # Top risky targets
    target_risk: dict[str, dict] = {}
    for f in findings:
        tid = f["target_id"]
        if tid not in target_risk:
            target_risk[tid] = {
                "target_id": tid,
                "target_name": f["target_name"],
                "risk_score": 0,
                "finding_count": 0,
            }
        target_risk[tid]["risk_score"] += severity_to_numeric(f["severity"])
        target_risk[tid]["finding_count"] += 1

    top_risky = sorted(
        target_risk.values(), key=lambda x: x["risk_score"], reverse=True
    )[:5]
    for tr in top_risky:
        tr["risk_score"] = round(tr["risk_score"], 1)

    return {
        "org_id": org_id,
        "overall_risk_score": overall_risk,
        "risk_level": risk_level,
        "critical_findings": severity_counts["CRITICAL"],
        "high_findings": severity_counts["HIGH"],
        "medium_findings": severity_counts["MEDIUM"],
        "low_findings": severity_counts["LOW"],
        "risk_by_type": risk_by_type_avg,
        "risk_by_target": top_risky,
        "last_calculated": datetime.utcnow().isoformat() + "Z",
    }


def get_recommendations(org_id: str, limit: int = 10) -> dict:
    """Get prioritized remediation recommendations."""
    recs = _get_mock_recommendations(org_id)
    recs.sort(key=lambda r: (SEVERITY_ORDER.index(r["severity"]) if r["severity"] in SEVERITY_ORDER else 99))

    open_recs = [r for r in recs if r["status"] == "open"]
    critical_open = sum(1 for r in open_recs if r["severity"] == "CRITICAL")

    return {
        "org_id": org_id,
        "recommendations": recs[:limit],
        "total": len(recs),
        "open_count": len(open_recs),
        "critical_count": critical_open,
    }


def get_trends(org_id: str, days: int = 30) -> dict:
    """Get posture trends, findings velocity, and remediation rate over time."""
    # Generate mock trend data
    posture_trend = []
    base_score = calculate_posture(org_id)["score"]
    for i in range(days, -1, -1):
        date = (datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d")
        # Vary score slightly (±5) around current with upward trend
        variation = int(((days - i) / days) * 5) - 2  # trend upward over period
        noise = (hash(f"{org_id}{date}") % 7) - 3
        score = max(0, min(100, base_score + variation + noise))
        posture_trend.append({
            "date": date,
            "score": score,
            "grade": score_to_grade(score),
        })

    # Findings velocity
    total_daily = []
    opened_total = 0
    closed_total = 0
    for i in range(days, -1, -1):
        date = (datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d")
        opened = max(0, ((hash(f"{org_id}open{date}") % 4)))
        closed = max(0, ((hash(f"{org_id}close{date}") % 4) - 1))
        opened_total += opened
        closed_total += closed
        total_daily.append({
            "date": date,
            "opened": opened,
            "closed": closed,
            "net": opened - closed,
        })

    # Remediation rate
    recs = _get_mock_recommendations(org_id)
    total_recs = len(recs)
    resolved = sum(1 for r in recs if r["status"] == "resolved")
    in_progress = sum(1 for r in recs if r["status"] == "in_progress")
    open_count_total = sum(1 for r in recs if r["status"] == "open")

    resolution_rate = (resolved / total_recs * 100) if total_recs > 0 else 100.0
    # Mock avg time to resolve based on severity distribution
    avg_ttr = 14.0  # days
    if recs:
        critical_recs = [r for r in recs if r["severity"] == "CRITICAL"]
        if critical_recs:
            avg_ttr = 7.0  # faster for critical

    return {
        "org_id": org_id,
        "posture_trend": posture_trend,
        "findings_velocity": {
            "org_id": org_id,
            "period_days": days,
            "findings_opened": opened_total,
            "findings_closed": closed_total,
            "net_change": opened_total - closed_total,
            "daily_data": total_daily,
        },
        "remediation_rate": {
            "org_id": org_id,
            "total_recommendations": total_recs,
            "resolved": resolved,
            "in_progress": in_progress,
            "open": open_count_total,
            "resolution_rate_pct": round(resolution_rate, 1),
            "avg_time_to_resolve_days": round(avg_ttr, 1),
        },
    }


def get_target_assessment_status(target_id: str, org_id: str) -> dict | None:
    """Get assessment status for a specific target."""
    target = db_module.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ? AND org_id = ?",
        (target_id, org_id),
    )
    if not target:
        return None

    findings = _get_mock_findings_for_target(target)
    tid_hash = sum(ord(c) for c in target_id) % 100

    # Assessment status depends on findings
    if tid_hash >= 85:
        assessment_status = "completed"
        last_assessed = (datetime.utcnow() - timedelta(days=tid_hash % 30)).isoformat() + "Z"
    elif tid_hash >= 60:
        assessment_status = "in_progress"
        last_assessed = None
    else:
        assessment_status = "not_assessed"
        last_assessed = None

    sev_sum = sum(severity_to_numeric(f["severity"]) for f in findings)
    max_possible = len(findings) * max(SEVERITY_WEIGHTS.values()) if findings else 1
    score = int(round(100 * (1 - sev_sum / max_possible))) if findings else None

    recs = [r for r in _get_mock_recommendations(org_id) if r["target_id"] == target_id]

    return {
        "target_id": target_id,
        "assessment_status": assessment_status,
        "last_assessed_at": last_assessed,
        "score": score,
        "findings_count": len(findings),
        "recommendations_count": len(recs),
    }


# ── Internal helpers for ERS dimension 3 (certifications) ──────────

def _get_org_certifications(org_id: str) -> list[str]:
    """Get list of certifications for an org."""
    certs = db_module.db_pool.fetch_all(
        "SELECT * FROM certs WHERE org_id = ?",
        (org_id,),
    )
    return [c["name"] for c in certs]


def _get_recent_change_count(org_id: str) -> int:
    """Count recent changes (updates/creates) for targets in the last 30 days."""
    cutoff = (datetime.utcnow() - timedelta(days=30)).isoformat()
    result = db_module.db_pool.fetch_one(
        "SELECT COUNT(*) as cnt FROM targets WHERE org_id = ? AND updated_at >= ?",
        (org_id, cutoff),
    )
    return result["cnt"] if result else 0
