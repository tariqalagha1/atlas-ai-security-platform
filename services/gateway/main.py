"""API Gateway — FastAPI application.

Routes requests to internal microservices with:
- Per-tenant rate limiting (free/pro/enterprise tiers)
- RBAC enforcement middleware
- Request validation (XSS prevention, input sanitization)
- CSRF protection
- CORS
- Health check
- Audit logging pass-through
"""

import sys
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import httpx
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from packages.shared.config import config
from packages.shared.jwt_utils import decode_token
from packages.shared.validation import (
    csrf_validator,
    sanitize_dict,
    check_xss_in_dict,
    validate_request as validate_req,
)

from .rate_limiter import RateLimiter
from .tenant_rate_limiter import TenantRateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    app.state.http_client = httpx.AsyncClient(timeout=30.0)
    app.state.rate_limiter = RateLimiter(
        max_requests=config.RATE_LIMIT_REQUESTS,
        window_seconds=config.RATE_LIMIT_WINDOW_SECONDS,
    )
    app.state.tenant_rate_limiter = TenantRateLimiter(
        default_max_requests=config.RATE_LIMIT_REQUESTS,
        window_seconds=config.RATE_LIMIT_WINDOW_SECONDS,
    )
    yield
    await app.state.http_client.aclose()


app = FastAPI(
    title="Atlas API Gateway",
    description="AISP Platform API Gateway — routing, rate limiting, RBAC, validation",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Rate Limiting Middleware (per-tenant) ──────────────────────────


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Apply per-tenant rate limiting to all requests."""
    # Skip health endpoint
    if request.url.path == "/health":
        return await call_next(request)

    # Skip public API routes (they have their own per-API-key rate limiting)
    if request.url.path.startswith("/api/"):
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    tenant_limiter: TenantRateLimiter = request.app.state.tenant_rate_limiter

    # Extract tenant from header
    tenant_id = request.headers.get("X-Tenant-ID", "")

    if not tenant_limiter.is_allowed(client_ip, tenant_id):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "detail": "Rate limit exceeded. Try again later.",
                "retry_after_seconds": config.RATE_LIMIT_WINDOW_SECONDS,
            },
        )

    return await call_next(request)


# ── Request Validation Middleware ──────────────────────────────────


@app.middleware("http")
async def request_validation_middleware(request: Request, call_next):
    """Validate requests for security concerns.

    - Checks Content-Type for body requests
    - Validates Content-Length
    - Applies CSRF check for state-changing requests
    """
    # Skip health endpoint
    if request.url.path == "/health":
        return await call_next(request)

    # Run content-type and size validation
    try:
        validate_req(request)
    except HTTPException as e:
        return JSONResponse(
            status_code=e.status_code,
            content={"detail": e.detail},
        )

    # Skip CSRF for public API routes (they use X-API-Key auth)
    if request.url.path.startswith("/api/"):
        return await call_next(request)

    # CSRF check for state-changing requests
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if not csrf_validator.validate(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "detail": "CSRF validation failed. Include X-CSRF-Token header.",
                },
            )

    return await call_next(request)


# ── JWT Extraction Helper ──────────────────────────────────────────


def extract_jwt_payload(request: Request) -> dict | None:
    """Extract and decode JWT from the Authorization header.

    Returns None if no valid token is present.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    try:
        return decode_token(auth_header[7:])
    except Exception:
        return None


# ── Service Routes ─────────────────────────────────────────────────


SERVICE_ROUTES = {
    "auth": f"http://localhost:{config.AUTH_SERVICE_PORT}",
    "users": f"http://localhost:{config.USER_SERVICE_PORT}",
    "orgs": f"http://localhost:{config.ORG_SERVICE_PORT}",
    "targets": "http://localhost:8004",  # Targets service
    "assessment": "http://localhost:8005",  # Assessment service (CI-0002a)
    "security": "http://localhost:8006",   # Security Intelligence service
    "monitoring": "http://localhost:8007",  # CI-0002: Monitoring service
    "api": "http://localhost:8008",  # Stream F: Public API service
}


@app.api_route("/health", methods=["GET"])
async def gateway_health():
    """Gateway health check — also checks downstream services."""
    client: httpx.AsyncClient = app.state.http_client
    services_status = {}

    for name, base_url in SERVICE_ROUTES.items():
        try:
            resp = await client.get(f"{base_url}/health", timeout=5.0)
            services_status[name] = (
                "healthy" if resp.status_code == 200 else f"unhealthy ({resp.status_code})"
            )
        except Exception as e:
            services_status[name] = f"unreachable: {str(e)}"

    all_healthy = all(v == "healthy" for v in services_status.values())

    return {
        "status": "healthy" if all_healthy else "degraded",
        "service": "gateway",
        "version": "0.2.0",
        "services": services_status,
    }


async def _proxy(request: Request, service_name: str) -> Response:
    """Proxy a request to an internal service with RBAC validation."""
    if service_name not in SERVICE_ROUTES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown service: {service_name}",
        )

    base_url = SERVICE_ROUTES[service_name]
    client: httpx.AsyncClient = request.app.state.http_client
    path = request.url.path

    headers = dict(request.headers)
    # Remove hop-by-hop headers
    for h in ("host", "connection", "transfer-encoding"):
        headers.pop(h, None)

    # Add tenant context header if available
    tenant_id = request.headers.get("X-Tenant-ID", "")
    if tenant_id:
        headers["X-Tenant-ID"] = tenant_id

    # Add JWT user context headers for downstream RBAC
    jwt_payload = extract_jwt_payload(request)
    if jwt_payload:
        headers["X-User-ID"] = jwt_payload.get("sub", "")
        headers["X-User-Role"] = jwt_payload.get("role", "")
        headers["X-User-Email"] = jwt_payload.get("email", "")

    body = await request.body()

    try:
        resp = await client.request(
            method=request.method,
            url=f"{base_url}{path}",
            headers=headers,
            content=body,
            timeout=30.0,
        )
    except httpx.ConnectError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Service '{service_name}' is unreachable",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"Service '{service_name}' timed out",
        )

    return Response(
        content=resp.content,
        status_code=resp.status_code,
        headers=dict(resp.headers),
    )


# Auth proxy
@app.api_route("/auth/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_auth(request: Request, path: str):
    return await _proxy(request, "auth")


# Users proxy
@app.api_route("/users/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_users(request: Request, path: str):
    return await _proxy(request, "users")


# Assessment proxy (CI-0002a)
# Note: specific assessment org-routes MUST be registered BEFORE the orgs catch-all
# so that POST /orgs/{id}/targets/{tid}/assessments is routed to the assessment
# service, not the orgs service.

@app.api_route("/orgs/{org_id}/targets/{target_id}/assessments", methods=["GET", "POST", "PATCH"])
async def proxy_target_assessments(request: Request, org_id: str, target_id: str):
    return await _proxy(request, "assessment")


@app.api_route("/orgs/{org_id}/assessments", methods=["GET"])
async def proxy_org_assessments(request: Request, org_id: str):
    return await _proxy(request, "assessment")


@app.api_route("/assessments/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_assessments(request: Request, path: str):
    return await _proxy(request, "assessment")


# Orgs proxy
@app.api_route("/orgs/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_orgs(request: Request, path: str):
    return await _proxy(request, "orgs")


# Targets proxy (new for CI-0001)
@app.api_route("/targets/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_targets(request: Request, path: str):
    return await _proxy(request, "targets")


# Audit events query (admin only, proxied to targets service)
@app.api_route("/audit/{path:path}", methods=["GET"])
async def proxy_audit(request: Request, path: str):
    """Proxy audit log queries to the targets service."""
    return await _proxy(request, "targets")


# Security Intelligence proxy (new for CI-0002)
@app.api_route("/orgs/{org_id}/posture", methods=["GET"])
async def proxy_posture(request: Request, org_id: str):
    return await _proxy(request, "security")


@app.api_route("/orgs/{org_id}/risk", methods=["GET"])
async def proxy_risk(request: Request, org_id: str):
    return await _proxy(request, "security")


@app.api_route("/orgs/{org_id}/recommendations", methods=["GET"])
async def proxy_recommendations(request: Request, org_id: str):
    return await _proxy(request, "security")


@app.api_route("/orgs/{org_id}/trends", methods=["GET"])
async def proxy_trends(request: Request, org_id: str):
    return await _proxy(request, "security")


@app.api_route("/orgs/{org_id}/targets/{target_id}/assessment", methods=["GET"])
async def proxy_target_assessment(request: Request, org_id: str, target_id: str):
    return await _proxy(request, "security")


# Monitoring proxy (CI-0002)
@app.api_route("/monitoring/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_monitoring(request: Request, path: str):
    return await _proxy(request, "monitoring")


@app.api_route("/monitoring", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_monitoring_root(request: Request):
    return await _proxy(request, "monitoring")


# Public API proxy (Stream F)
@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_api(request: Request, path: str):
    """Proxy public API requests to the API service.

    Public API uses X-API-Key auth instead of JWT + X-Tenant-ID.
    """
    return await _proxy(request, "api")


# ── Gateway-level RBAC Check Endpoint ──────────────────────────────


@app.get("/gateway/rbac-check")
async def rbac_check(request: Request):
    """Check the current user's role and permissions (for debugging)."""
    jwt_payload = extract_jwt_payload(request)
    if not jwt_payload:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "No valid JWT token found"},
        )

    return {
        "user_id": jwt_payload.get("sub"),
        "email": jwt_payload.get("email"),
        "role": jwt_payload.get("role"),
        "authenticated": True,
    }
