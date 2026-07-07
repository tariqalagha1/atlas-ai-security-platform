"""API Service — Public REST API (Stream F).

Endpoints:
    POST   /api/v1/auth/token            — Generate API key
    GET    /api/v1/targets               — List targets
    POST   /api/v1/targets               — Create target
    GET    /api/v1/targets/{id}          — Get target
    GET    /api/v1/assessments           — List assessments
    POST   /api/v1/assessments           — Trigger assessment
    GET    /api/v1/assessments/{id}      — Get assessment
    GET    /api/v1/evidence              — List evidence
    GET    /api/v1/reports               — List reports
    GET    /api/v1/posture               — Get posture score
    GET    /api/v1/sdk                   — OpenAPI spec
    POST   /api/v1/webhooks              — Register webhook
    GET    /api/v1/webhooks              — List webhooks
    DELETE /api/v1/webhooks/{id}         — Delete webhook
    GET    /health                       — Health check
"""

import json
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from packages.shared import database
from packages.shared.validation import sanitize_string

from .auth import (
    check_api_version,
    create_api_key,
    list_api_keys,
    revoke_api_key,
    validate_api_key,
    TIER_LIMITS as AUTH_TIER_LIMITS,
)
from .rate_limiter import ApiKeyRateLimiter
from .schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyListResponse,
    ApiKeyResponse,
    DeprecationNotice,
    ErrorResponse,
    EvidenceListResponse,
    EvidenceRef,
    Pagination,
    PostureResponse,
    PublicAssessmentCreate,
    PublicAssessmentListResponse,
    PublicAssessmentResponse,
    PublicTargetCreate,
    PublicTargetListResponse,
    PublicTargetResponse,
    RateLimitInfo,
    ReportListResponse,
    ReportResponse,
    SDKResponse,
    WebhookDeliveryListResponse,
    WebhookDeliveryResponse,
    WebhookListResponse,
    WebhookRegisterRequest,
    WebhookResponse,
    now_iso,
)
from .sdk import OPENAPI_SPEC
from .webhooks import (
    delete_webhook,
    deliver_event,
    get_deliveries,
    get_webhook,
    list_webhooks,
    register_webhook,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    database.db_pool.init_schema()
    # Ensure API keys table exists
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS api_keys (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            key_hash TEXT NOT NULL UNIQUE,
            key_prefix TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT 'free',
            org_id TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            expires_at TEXT NOT NULL,
            last_used_at TEXT
        )
    """)
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON api_keys(key_hash)",
    )
    database.db_pool.execute(
        "CREATE INDEX IF NOT EXISTS idx_api_keys_org_id ON api_keys(org_id)",
    )
    # Ensure webhook secrets table exists (with secret column for HMAC signing)
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS webhook_secrets (
            webhook_id TEXT PRIMARY KEY,
            secret_hash TEXT NOT NULL,
            secret TEXT NOT NULL DEFAULT ''
        )
    """)
    # Migration: add secret column if table existed from older schema
    try:
        database.db_pool.execute(
            "ALTER TABLE webhook_secrets ADD COLUMN secret TEXT NOT NULL DEFAULT ''"
        )
    except Exception:
        pass  # column already exists
    app.state.rate_limiter = ApiKeyRateLimiter()
    yield


app = FastAPI(
    title="Atlas Platform Public API",
    description="Public REST API for AI system security assessment and posture management",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Version Enforcement Middleware ────────────────────────────────


@app.middleware("http")
async def version_middleware(request: Request, call_next):
    """Enforce API versioning on all /api/v1/ routes."""
    if request.url.path.startswith("/api/v1/"):
        try:
            check_api_version(request)
        except HTTPException as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"error": e.detail},
                headers=getattr(e, "headers", {}),
            )
    response = await call_next(request)
    return response


# ── Rate Limit Middleware (per API key) ────────────────────────────


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Apply tiered rate limiting to API routes."""
    if not request.url.path.startswith("/api/v1/"):
        return await call_next(request)
    if request.url.path in ("/api/v1/auth/token", "/health"):
        return await call_next(request)

    api_key = request.headers.get("X-API-Key", "")
    if not api_key:
        return await call_next(request)  # Auth middleware will reject

    import hashlib
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    row = database.db_pool.fetch_one(
        "SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,)
    )

    if row:
        limiter: ApiKeyRateLimiter = request.app.state.rate_limiter
        tier = row["tier"]
        allowed, limit, remaining, reset_at = limiter.is_allowed(row["id"], tier)

        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "Rate limit exceeded",
                    "detail": f"Tier '{tier}' allows {limit} requests per minute",
                    "retry_after_seconds": max(1, int(reset_at - __import__("time").time())),
                },
                headers={
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(reset_at)),
                    "Retry-After": str(max(1, int(reset_at - __import__("time").time()))),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit) if limit > 0 else "unlimited"
        response.headers["X-RateLimit-Remaining"] = str(remaining) if remaining >= 0 else "unlimited"
        response.headers["X-RateLimit-Reset"] = str(int(reset_at))
        return response

    return await call_next(request)


# ── Health Check ──────────────────────────────────────────────────


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "api",
        "version": "1.0.0",
    }


# ═══════════════════════════════════════════════════════════════════
# Auth endpoints
# ═══════════════════════════════════════════════════════════════════


@app.post("/api/v1/auth/token", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key_endpoint(body: ApiKeyCreateRequest, request: Request):
    """Generate a new API key.

    The full key is returned only once in the response.
    Store it securely — it cannot be retrieved again.

    Rate limit tier determines your request quota:
      - free: 100 req/min
      - pro: 1,000 req/min
      - enterprise: unlimited
    """
    result = create_api_key(
        name=body.name,
        tier=body.tier.value,
        org_id=body.org_id,
        expires_in_days=body.expires_in_days,
    )

    api_key_row = result["api_key"]
    return ApiKeyCreateResponse(
        api_key=ApiKeyResponse(
            id=api_key_row["id"],
            name=api_key_row["name"],
            key_prefix=api_key_row["key_prefix"],
            tier=api_key_row["tier"],
            org_id=api_key_row["org_id"],
            is_active=bool(api_key_row["is_active"]),
            created_at=api_key_row["created_at"],
            expires_at=api_key_row["expires_at"],
            last_used_at=api_key_row.get("last_used_at"),
        ),
        secret=result["secret"],
    )


# ═══════════════════════════════════════════════════════════════════
# Targets endpoints
# ═══════════════════════════════════════════════════════════════════


def _row_to_target_response(row: dict) -> PublicTargetResponse:
    """Convert a DB row to PublicTargetResponse."""
    caps_raw = row.get("capabilities", "[]")
    tags_raw = row.get("tags", "[]")
    try:
        capabilities = json.loads(caps_raw)
    except (json.JSONDecodeError, TypeError):
        capabilities = []
    try:
        tags = json.loads(tags_raw)
    except (json.JSONDecodeError, TypeError):
        tags = []

    return PublicTargetResponse(
        id=row["id"],
        name=row["name"],
        type=row["type"],
        provider=row.get("provider", ""),
        endpoint_url=row.get("endpoint_url", ""),
        capabilities=capabilities,
        description=row.get("description", ""),
        tags=tags,
        classification=row.get("classification", ""),
        status=row.get("status", "REGISTERED"),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
    )


@app.get("/api/v1/targets", response_model=PublicTargetListResponse)
async def list_targets(
    request: Request,
    type: str | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """List AI system targets with optional filtering."""
    _ = validate_api_key(request)

    conditions = []
    params = []

    if type:
        conditions.append("t.type = ?")
        params.append(type)
    if status_filter:
        conditions.append("t.status = ?")
        params.append(status_filter)
    if search:
        conditions.append("(t.name LIKE ? OR t.description LIKE ?)")
        search_param = f"%{search}%"
        params.extend([search_param, search_param])

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    count_rows = database.db_pool.fetch_all(
        f"SELECT COUNT(*) as cnt FROM targets t {where_clause}",
        tuple(params),
    )
    total = count_rows[0]["cnt"] if count_rows else 0

    params.extend([limit, offset])
    rows = database.db_pool.fetch_all(
        f"""SELECT t.* FROM targets t
            {where_clause}
            ORDER BY t.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    return PublicTargetListResponse(
        targets=[_row_to_target_response(r) for r in rows],
        total=total,
    )


@app.post("/api/v1/targets", response_model=PublicTargetResponse, status_code=status.HTTP_201_CREATED)
async def create_target(body: PublicTargetCreate, request: Request):
    """Register a new AI system target."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    # Verify organization exists
    org = database.db_pool.fetch_one(
        "SELECT id FROM organizations WHERE id = ?", (org_id,)
    )
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Look up the tenant UUID for this org (targets.tenant_id FK → tenants.id)
    tenant = database.db_pool.fetch_one(
        "SELECT id FROM tenants WHERE org_id = ? LIMIT 1", (org_id,)
    )
    if not tenant:
        # Auto-create a default tenant for the org
        tenant_id = str(uuid.uuid4())
        tenant_slug = f"default-{org_id}"
        database.db_pool.execute(
            "INSERT INTO tenants (id, org_id, name, slug) VALUES (?, ?, ?, ?)",
            (tenant_id, org_id, "Default", tenant_slug),
        )
    else:
        tenant_id = tenant["id"]

    target_id = str(uuid.uuid4())
    database.db_pool.execute(
        """INSERT INTO targets
           (id, tenant_id, org_id, name, type, provider, endpoint_url,
            capabilities, description, tags, classification, status, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            target_id,
            tenant_id,
            org_id,
            sanitize_string(body.name),
            body.type.value,
            body.provider,
            body.endpoint_url,
            json.dumps(body.capabilities),
            sanitize_string(body.description),
            json.dumps(body.tags),
            body.classification,
            "REGISTERED",
            api_key["id"],
        ),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )
    return _row_to_target_response(created)


@app.get("/api/v1/targets/{target_id}", response_model=PublicTargetResponse)
async def get_target(target_id: str, request: Request):
    """Get a specific AI system target by ID."""
    _ = validate_api_key(request)

    target = database.db_pool.fetch_one(
        "SELECT * FROM targets WHERE id = ?", (target_id,)
    )
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    return _row_to_target_response(target)


# ═══════════════════════════════════════════════════════════════════
# Assessments endpoints
# ═══════════════════════════════════════════════════════════════════


def _row_to_assessment_response(row: dict) -> PublicAssessmentResponse:
    """Convert DB row to PublicAssessmentResponse."""
    try:
        modules = json.loads(row.get("modules", "[]")) if isinstance(row.get("modules"), str) else row.get("modules", [])
    except (json.JSONDecodeError, TypeError):
        modules = []
    try:
        findings = json.loads(row.get("findings", "[]")) if isinstance(row.get("findings"), str) else row.get("findings", [])
    except (json.JSONDecodeError, TypeError):
        findings = []
    try:
        evidence_refs = json.loads(row.get("evidence_refs", "[]")) if isinstance(row.get("evidence_refs"), str) else row.get("evidence_refs", [])
    except (json.JSONDecodeError, TypeError):
        evidence_refs = []

    return PublicAssessmentResponse(
        id=row["id"],
        mission_id=row["mission_id"],
        target_id=row["target_id"],
        org_id=row["org_id"],
        status=row["status"],
        modules=modules,
        findings=findings,
        evidence_refs=evidence_refs,
        notes=row.get("notes", ""),
        priority=row.get("priority", 5),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
        started_at=row.get("started_at"),
        completed_at=row.get("completed_at"),
        certified_at=row.get("certified_at"),
    )


@app.get("/api/v1/assessments", response_model=PublicAssessmentListResponse)
async def list_assessments(
    request: Request,
    status_filter: str | None = None,
    target_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """List security assessments with optional filtering."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    conditions = ["a.org_id = ?"]
    params = [org_id]

    if status_filter:
        conditions.append("a.status = ?")
        params.append(status_filter.upper())
    if target_id:
        conditions.append("a.target_id = ?")
        params.append(target_id)

    where_clause = "WHERE " + " AND ".join(conditions)

    count_rows = database.db_pool.fetch_all(
        f"SELECT COUNT(*) as cnt FROM assessments a {where_clause}",
        tuple(params),
    )
    total = count_rows[0]["cnt"] if count_rows else 0

    params.extend([limit, offset])
    rows = database.db_pool.fetch_all(
        f"""SELECT a.* FROM assessments a
            {where_clause}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    return PublicAssessmentListResponse(
        assessments=[_row_to_assessment_response(r) for r in rows],
        total=total,
    )


@app.post("/api/v1/assessments", response_model=PublicAssessmentResponse, status_code=status.HTTP_201_CREATED)
async def create_assessment(body: PublicAssessmentCreate, request: Request):
    """Trigger a new security assessment against a target."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    # Verify target exists and belongs to org
    target = database.db_pool.fetch_one(
        "SELECT id, name FROM targets WHERE id = ? AND org_id = ?",
        (body.target_id, org_id),
    )
    if not target:
        raise HTTPException(
            status_code=404,
            detail="Target not found in this organization",
        )

    assessment_id = str(uuid.uuid4())
    mission_short = uuid.uuid4().hex[:8].upper()
    mission_id = f"AISP-MISSION-{mission_short}"

    modules = body.modules or ["SD-PTI", "SD-RAG", "SD-ARC", "SD-DATA", "SD-API", "SD-IDM", "SD-MON", "SD-RES"]
    priority = body.priority

    database.db_pool.execute(
        """INSERT INTO assessments
           (id, mission_id, target_id, org_id, status, modules,
            findings, evidence_refs, notes, priority, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            assessment_id,
            mission_id,
            body.target_id,
            org_id,
            "QUEUED",
            json.dumps(modules),
            "[]",
            "[]",
            body.notes or "",
            priority,
            api_key["id"],
        ),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )

    # Fire webhook: assessment.completed event
    # In production this fires from the background assessment runner when status transitions to COMPLETED.
    # Here we fire it immediately as a simulation for testing and integration purposes.
    import threading
    threading.Thread(
        target=deliver_event,
        args=("assessment.completed", {
            "assessment_id": assessment_id,
            "mission_id": mission_id,
            "target_id": body.target_id,
            "org_id": org_id,
            "status": "QUEUED",
            "modules": modules,
        }, org_id),
        daemon=True,
    ).start()

    return _row_to_assessment_response(created)


@app.get("/api/v1/assessments/{assessment_id}", response_model=PublicAssessmentResponse)
async def get_assessment(assessment_id: str, request: Request):
    """Get a specific assessment by ID."""
    api_key = validate_api_key(request)

    row = database.db_pool.fetch_one(
        "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Assessment not found")

    return _row_to_assessment_response(row)


# ═══════════════════════════════════════════════════════════════════
# Evidence endpoints
# ═══════════════════════════════════════════════════════════════════


@app.get("/api/v1/evidence", response_model=EvidenceListResponse)
async def list_evidence(
    request: Request,
    assessment_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """List assessment evidence references."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    conditions = ["a.org_id = ?"]
    params = [org_id]

    if assessment_id:
        conditions.append("a.id = ?")
        params.append(assessment_id)

    where_clause = "WHERE " + " AND ".join(conditions)

    count_rows = database.db_pool.fetch_all(
        f"SELECT COUNT(*) as cnt FROM assessments a {where_clause}",
        tuple(params),
    )
    total_count = count_rows[0]["cnt"] if count_rows else 0

    params.extend([limit, offset])
    rows = database.db_pool.fetch_all(
        f"""SELECT a.evidence_refs FROM assessments a
            {where_clause}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    all_evidence = []
    for r in rows:
        try:
            refs = json.loads(r["evidence_refs"]) if isinstance(r["evidence_refs"], str) else r["evidence_refs"]
            if isinstance(refs, list):
                all_evidence.extend(refs)
        except (json.JSONDecodeError, TypeError):
            pass

    total = len(all_evidence)
    paged = all_evidence[offset:offset + limit]

    return EvidenceListResponse(
        evidence=[EvidenceRef(**e) if isinstance(e, dict) else EvidenceRef(ref_type=str(e), ref_id="", summary=None) for e in paged],
        total=total,
    )


# ═══════════════════════════════════════════════════════════════════
# Reports endpoints
# ═══════════════════════════════════════════════════════════════════


@app.get("/api/v1/reports", response_model=ReportListResponse)
async def list_reports(
    request: Request,
    format: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """List available reports.

    Reports are generated from completed assessments and include
    security posture summaries, finding breakdowns, and compliance status.
    """
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    # Generate report summaries from completed/certified assessments
    rows = database.db_pool.fetch_all(
        """SELECT a.* FROM assessments a
           WHERE a.org_id = ? AND a.status IN ('COMPLETED', 'CERTIFIED')
           ORDER BY a.created_at DESC
           LIMIT ? OFFSET ?""",
        (org_id, limit, offset),
    )

    count_rows = database.db_pool.fetch_all(
        "SELECT COUNT(*) as cnt FROM assessments WHERE org_id = ? AND status IN ('COMPLETED', 'CERTIFIED')",
        (org_id,),
    )
    total = count_rows[0]["cnt"] if count_rows else 0

    reports = []
    for row in rows:
        findings_raw = row.get("findings", "[]")
        try:
            findings = json.loads(findings_raw) if isinstance(findings_raw, str) else findings_raw
        except (json.JSONDecodeError, TypeError):
            findings = []

        severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
        for f in (findings or []):
            if isinstance(f, dict):
                sev = f.get("severity", "INFO")
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

        reports.append(ReportResponse(
            id=row["id"],
            org_id=org_id,
            target_id=row.get("target_id"),
            format=format or "json",
            generated_at=row.get("completed_at") or row.get("created_at", ""),
            summary={
                "mission_id": row.get("mission_id", ""),
                "status": row.get("status", ""),
                "findings_count": len(findings or []),
                "severity_breakdown": severity_counts,
                "modules": row.get("modules", "[]"),
            },
        ))

    return ReportListResponse(reports=reports, total=total)


# ═══════════════════════════════════════════════════════════════════
# Posture endpoints
# ═══════════════════════════════════════════════════════════════════


@app.get("/api/v1/posture", response_model=PostureResponse)
async def get_posture(request: Request):
    """Get the security posture score for the authenticated organization."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    # Query posture from DB (populated by security service)
    posture = database.db_pool.fetch_one(
        "SELECT * FROM posture_scores WHERE org_id = ?",
        (org_id,),
    )

    if not posture:
        # Compute on-the-fly from assessments
        assessments = database.db_pool.fetch_all(
            "SELECT * FROM assessments WHERE org_id = ? AND status IN ('COMPLETED', 'CERTIFIED')",
            (org_id,),
        )

        total_assessments = len(assessments)
        critical = high = medium = low = 0
        all_findings = []
        for a in assessments:
            findings_raw = a.get("findings", "[]")
            try:
                f = json.loads(findings_raw) if isinstance(findings_raw, str) else findings_raw
                if isinstance(f, list):
                    all_findings.extend(f)
            except (json.JSONDecodeError, TypeError):
                pass

        for f in all_findings:
            if isinstance(f, dict):
                sev = f.get("severity", "INFO")
                if sev == "CRITICAL":
                    critical += 1
                elif sev == "HIGH":
                    high += 1
                elif sev == "MEDIUM":
                    medium += 1
                elif sev == "LOW":
                    low += 1

        finding_count = len(all_findings)
        # Simple score: start at 100, subtract for findings
        score = max(0, 100 - (critical * 10) - (high * 5) - (medium * 2) - low)

        if score >= 90:
            level = "A"
        elif score >= 80:
            level = "B"
        elif score >= 70:
            level = "C"
        elif score >= 60:
            level = "D"
        else:
            level = "F"

        last_assessment = assessments[0]["completed_at"] if assessments and assessments[0].get("completed_at") else None

        return PostureResponse(
            org_id=org_id,
            overall_score=score,
            level=level,
            assessment_count=total_assessments,
            finding_count=finding_count,
            critical_count=critical,
            high_count=high,
            medium_count=medium,
            low_count=low,
            last_assessment_at=last_assessment,
            trend="stable",
            target_scores=[],
        )

    return PostureResponse(
        org_id=org_id,
        overall_score=posture["overall_score"],
        level=posture["level"],
        assessment_count=posture["assessment_count"],
        finding_count=posture["finding_count"],
        critical_count=posture["critical_count"],
        high_count=posture["high_count"],
        medium_count=posture["medium_count"],
        low_count=posture["low_count"],
        last_assessment_at=posture.get("last_assessment_at"),
        trend=posture.get("trend", "stable"),
        target_scores=[],
    )


# ═══════════════════════════════════════════════════════════════════
# Webhook endpoints
# ═══════════════════════════════════════════════════════════════════


@app.post("/api/v1/webhooks", response_model=WebhookResponse, status_code=status.HTTP_201_CREATED)
async def create_webhook(body: WebhookRegisterRequest, request: Request):
    """Register a new webhook endpoint for event notifications.

    Supported events:
      - assessment.completed: Fires when an assessment finishes
      - finding.created: Fires when a new finding is recorded
      - certification.issued: Fires when an assessment is certified

    The webhook secret is used to sign payloads with HMAC-SHA256.
    If not provided, one is auto-generated.
    """
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    result = register_webhook(
        name=body.name,
        url=body.url,
        events=[e.value for e in body.events],
        org_id=org_id,
        secret=body.secret,
        is_active=body.is_active,
    )

    events_list = json.loads(result.get("events", "[]")) if isinstance(result.get("events"), str) else result.get("events", [])

    return WebhookResponse(
        id=result["id"],
        name=result["name"],
        url=result["url"],
        events=events_list,
        is_active=bool(result["is_active"]),
        last_triggered_at=result.get("last_triggered_at"),
        created_at=result["created_at"],
        updated_at=result["updated_at"],
    )


@app.get("/api/v1/webhooks", response_model=WebhookListResponse)
async def list_webhooks_endpoint(request: Request):
    """List all registered webhooks for the organization."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    hooks = list_webhooks(org_id)

    result = []
    for h in hooks:
        events_list = json.loads(h.get("events", "[]")) if isinstance(h.get("events"), str) else h.get("events", [])
        result.append(WebhookResponse(
            id=h["id"],
            name=h["name"],
            url=h["url"],
            events=events_list,
            is_active=bool(h["is_active"]),
            last_triggered_at=h.get("last_triggered_at"),
            created_at=h["created_at"],
            updated_at=h["updated_at"],
        ))

    return WebhookListResponse(webhooks=result, total=len(result))


@app.delete("/api/v1/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook_endpoint(webhook_id: str, request: Request):
    """Delete a webhook registration."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    wh = get_webhook(webhook_id)
    if not wh or wh["org_id"] != org_id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    delete_webhook(webhook_id, org_id)


@app.get("/api/v1/webhooks/{webhook_id}/deliveries", response_model=WebhookDeliveryListResponse)
async def list_webhook_deliveries(webhook_id: str, request: Request, limit: int = 50):
    """Get delivery history for a webhook."""
    api_key = validate_api_key(request)
    org_id = api_key["org_id"]

    wh = get_webhook(webhook_id)
    if not wh or wh["org_id"] != org_id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    deliveries = get_deliveries(webhook_id, limit)

    result = []
    for d in deliveries:
        payload_raw = d.get("payload", "{}")
        try:
            payload = json.loads(payload_raw) if isinstance(payload_raw, str) else payload_raw
        except (json.JSONDecodeError, TypeError):
            payload = {}

        result.append(WebhookDeliveryResponse(
            id=d["id"],
            webhook_id=d["webhook_id"],
            event_type=d["event_type"],
            idempotency_key=d.get("idempotency_key"),
            payload=payload,
            response_status=d.get("response_status"),
            status=d["status"],
            error_message=d.get("error_message"),
            attempt_count=d.get("attempt_count"),
            created_at=d["created_at"],
        ))

    return WebhookDeliveryListResponse(deliveries=result, total=len(result))


# ═══════════════════════════════════════════════════════════════════
# SDK / OpenAPI endpoint
# ═══════════════════════════════════════════════════════════════════


@app.get("/api/v1/sdk")
async def get_sdk(request: Request):
    """Return the OpenAPI 3.1.0 specification for the Platform API.

    This can be used to generate client SDKs in any language using
    tools like openapi-generator, swagger-codegen, or directly with
    OpenAPI-compatible HTTP clients.
    """
    _ = validate_api_key(request)
    return SDKResponse(**OPENAPI_SPEC)


# ═══════════════════════════════════════════════════════════════════
# Deprecation Notices
# ═══════════════════════════════════════════════════════════════════


DEPRECATION_NOTICES: dict[str, DeprecationNotice] = {
    # Example: add deprecated endpoints here
    # "/api/v1/old-endpoint": DeprecationNotice(
    #     endpoint="/api/v1/old-endpoint",
    #     deprecation_date="2025-01-01",
    #     sunset_date="2025-07-01",
    #     migration_guide="Use /api/v1/new-endpoint instead",
    #     message="This endpoint is deprecated and will be removed",
    # ),
}


@app.middleware("http")
async def deprecation_middleware(request: Request, call_next):
    """Add deprecation headers for deprecated endpoints."""
    response = await call_next(request)

    if request.url.path in DEPRECATION_NOTICES:
        notice = DEPRECATION_NOTICES[request.url.path]
        response.headers["X-API-Deprecated"] = "true"
        response.headers["X-API-Deprecation-Date"] = notice.deprecation_date
        response.headers["X-API-Sunset-Date"] = notice.sunset_date
        response.headers["Sunset"] = notice.sunset_date

    return response
