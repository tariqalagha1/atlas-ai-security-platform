"""OpenAPI 3.1.0 specification for the Atlas Platform Public API.

This is served at GET /api/v1/sdk and provides the complete
OpenAPI specification that can be used to generate client SDKs.
"""

OPENAPI_SPEC = {
    "openapi": "3.1.0",
    "info": {
        "title": "Atlas Platform Public API",
        "description": (
            "Public REST API for the Atlas AISP Platform. "
            "Provides access to AI system targets, security assessments, "
            "evidence, reports, and security posture data.\n\n"
            "### Authentication\n"
            "All endpoints require an API key passed via the `X-API-Key` header. "
            "Generate a key at `POST /api/v1/auth/token`.\n\n"
            "### Rate Limiting\n"
            "Rate limits are per API key based on your tier:\n"
            "- Free: 100 requests/minute\n"
            "- Pro: 1,000 requests/minute\n"
            "- Enterprise: unlimited\n\n"
            "### Versioning\n"
            "The API is versioned via the `/api/v1/` prefix. "
            "Set `X-API-Version: 1` header for explicit versioning."
        ),
        "version": "1.0.0",
        "contact": {
            "name": "Atlas Platform Support",
            "url": "https://atlas-platform.example.com/support",
        },
    },
    "servers": [
        {"url": "https://api.atlas-platform.example.com", "description": "Production"},
        {"url": "http://localhost:8000", "description": "Local development (via gateway)"},
    ],
    "tags": [
        {"name": "Auth", "description": "API key management"},
        {"name": "Targets", "description": "AI system target management"},
        {"name": "Assessments", "description": "Security assessment operations"},
        {"name": "Evidence", "description": "Assessment evidence references"},
        {"name": "Reports", "description": "Assessment and compliance reports"},
        {"name": "Posture", "description": "Security posture scores"},
        {"name": "Webhooks", "description": "Webhook registration and management"},
        {"name": "SDK", "description": "SDK and API specification"},
    ],
    "paths": {
        "/api/v1/auth/token": {
            "post": {
                "tags": ["Auth"],
                "summary": "Generate API key",
                "operationId": "createApiKey",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name", "org_id"],
                                "properties": {
                                    "name": {"type": "string", "description": "Display name for this key"},
                                    "tier": {"type": "string", "enum": ["free", "pro", "enterprise"], "default": "free"},
                                    "org_id": {"type": "string", "description": "Owning organization ID"},
                                    "expires_in_days": {"type": "integer", "default": 365, "minimum": 1, "maximum": 3650},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "API key created"},
                    "400": {"description": "Invalid request"},
                },
                "security": [],  # No auth needed to create a key (admin creates via dashboard)
            }
        },
        "/api/v1/targets": {
            "get": {
                "tags": ["Targets"],
                "summary": "List targets",
                "operationId": "listTargets",
                "parameters": [
                    {"name": "type", "in": "query", "schema": {"type": "string"}},
                    {"name": "status", "in": "query", "schema": {"type": "string"}},
                    {"name": "search", "in": "query", "schema": {"type": "string"}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}},
                    {"name": "offset", "in": "query", "schema": {"type": "integer", "default": 0}},
                ],
                "responses": {
                    "200": {"description": "List of targets"},
                    "401": {"description": "Missing or invalid API key"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
            "post": {
                "tags": ["Targets"],
                "summary": "Create target",
                "operationId": "createTarget",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {
                                    "name": {"type": "string"},
                                    "type": {"type": "string", "enum": ["host", "ip_range", "domain", "cloud_account", "kubernetes_cluster", "api_endpoint", "repository", "custom"]},
                                    "provider": {"type": "string"},
                                    "endpoint_url": {"type": "string"},
                                    "capabilities": {"type": "array", "items": {"type": "string"}},
                                    "description": {"type": "string"},
                                    "tags": {"type": "array", "items": {"type": "string"}},
                                    "classification": {"type": "string"},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "Target created"},
                    "400": {"description": "Invalid request"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
        },
        "/api/v1/targets/{id}": {
            "get": {
                "tags": ["Targets"],
                "summary": "Get target by ID",
                "operationId": "getTarget",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {"description": "Target details"},
                    "404": {"description": "Target not found"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/assessments": {
            "get": {
                "tags": ["Assessments"],
                "summary": "List assessments",
                "operationId": "listAssessments",
                "parameters": [
                    {"name": "status", "in": "query", "schema": {"type": "string"}},
                    {"name": "target_id", "in": "query", "schema": {"type": "string"}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}},
                    {"name": "offset", "in": "query", "schema": {"type": "integer", "default": 0}},
                ],
                "responses": {
                    "200": {"description": "List of assessments"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
            "post": {
                "tags": ["Assessments"],
                "summary": "Trigger assessment",
                "operationId": "createAssessment",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["target_id"],
                                "properties": {
                                    "target_id": {"type": "string"},
                                    "modules": {"type": "array", "items": {"type": "string"}},
                                    "notes": {"type": "string"},
                                    "priority": {"type": "integer", "minimum": 1, "maximum": 10},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "Assessment triggered"},
                    "404": {"description": "Target not found"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
        },
        "/api/v1/assessments/{id}": {
            "get": {
                "tags": ["Assessments"],
                "summary": "Get assessment by ID",
                "operationId": "getAssessment",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {"description": "Assessment details"},
                    "404": {"description": "Assessment not found"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/evidence": {
            "get": {
                "tags": ["Evidence"],
                "summary": "List evidence references",
                "operationId": "listEvidence",
                "parameters": [
                    {"name": "assessment_id", "in": "query", "schema": {"type": "string"}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}},
                    {"name": "offset", "in": "query", "schema": {"type": "integer", "default": 0}},
                ],
                "responses": {
                    "200": {"description": "List of evidence references"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/reports": {
            "get": {
                "tags": ["Reports"],
                "summary": "List reports",
                "operationId": "listReports",
                "parameters": [
                    {"name": "format", "in": "query", "schema": {"type": "string", "enum": ["json", "pdf", "html"]}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}},
                    {"name": "offset", "in": "query", "schema": {"type": "integer", "default": 0}},
                ],
                "responses": {
                    "200": {"description": "List of reports"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/posture": {
            "get": {
                "tags": ["Posture"],
                "summary": "Get security posture",
                "operationId": "getPosture",
                "responses": {
                    "200": {"description": "Security posture score and details"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/webhooks": {
            "post": {
                "tags": ["Webhooks"],
                "summary": "Register webhook",
                "operationId": "registerWebhook",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name", "url", "events"],
                                "properties": {
                                    "name": {"type": "string"},
                                    "url": {"type": "string", "format": "uri"},
                                    "events": {"type": "array", "items": {"type": "string", "enum": ["assessment.completed", "finding.created", "certification.issued"]}},
                                    "secret": {"type": "string", "minLength": 16},
                                    "is_active": {"type": "boolean", "default": True},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "Webhook registered"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
            "get": {
                "tags": ["Webhooks"],
                "summary": "List webhooks",
                "operationId": "listWebhooks",
                "responses": {
                    "200": {"description": "List of webhooks"},
                },
                "security": [{"ApiKeyAuth": []}],
            },
        },
        "/api/v1/webhooks/{id}": {
            "delete": {
                "tags": ["Webhooks"],
                "summary": "Delete webhook",
                "operationId": "deleteWebhook",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                ],
                "responses": {
                    "204": {"description": "Webhook deleted"},
                    "404": {"description": "Webhook not found"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
        "/api/v1/sdk": {
            "get": {
                "tags": ["SDK"],
                "summary": "Get OpenAPI specification",
                "operationId": "getSDK",
                "responses": {
                    "200": {"description": "OpenAPI 3.1.0 specification"},
                },
                "security": [{"ApiKeyAuth": []}],
            }
        },
    },
    "components": {
        "securitySchemes": {
            "ApiKeyAuth": {
                "type": "apiKey",
                "in": "header",
                "name": "X-API-Key",
                "description": "API key for authentication. Generate at POST /api/v1/auth/token",
            }
        },
        "schemas": {
            "Error": {
                "type": "object",
                "properties": {
                    "error": {"type": "string"},
                    "detail": {"type": "string"},
                    "request_id": {"type": "string"},
                },
            },
            "Target": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "type": {"type": "string"},
                    "provider": {"type": "string"},
                    "endpoint_url": {"type": "string"},
                    "capabilities": {"type": "array", "items": {"type": "string"}},
                    "description": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "classification": {"type": "string"},
                    "status": {"type": "string"},
                    "created_at": {"type": "string", "format": "date-time"},
                    "updated_at": {"type": "string", "format": "date-time"},
                },
            },
            "Assessment": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "mission_id": {"type": "string"},
                    "target_id": {"type": "string"},
                    "org_id": {"type": "string"},
                    "status": {"type": "string", "enum": ["QUEUED", "RUNNING", "COMPLETED", "CERTIFIED", "FAILED"]},
                    "modules": {"type": "array", "items": {"type": "string"}},
                    "findings": {"type": "array"},
                    "priority": {"type": "integer"},
                    "created_at": {"type": "string", "format": "date-time"},
                    "completed_at": {"type": "string", "format": "date-time"},
                    "certified_at": {"type": "string", "format": "date-time"},
                },
            },
        },
    },
}
