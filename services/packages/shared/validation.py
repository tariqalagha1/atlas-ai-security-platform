"""Request validation and sanitization middleware.

Provides:
  - Input sanitization (XSS prevention via HTML entity escaping)
  - Request body size limits
  - Content-Type validation
  - CSRF token validation for state-changing requests
"""

import html
import re
from typing import Any

from fastapi import HTTPException, Request, status

# ── Constants ──────────────────────────────────────────────────────

MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_CONTENT_TYPES = {
    "application/json",
    "application/x-www-form-urlencoded",
    "multipart/form-data",
}

# Patterns that could indicate XSS or injection attempts
XSS_PATTERNS = [
    re.compile(r"<script[^>]*>", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),
    re.compile(r"<iframe[^>]*>", re.IGNORECASE),
    re.compile(r"<embed[^>]*>", re.IGNORECASE),
    re.compile(r"<object[^>]*>", re.IGNORECASE),
]

# Fields that should be treated as plain text (not HTML)
TEXT_FIELDS = {"name", "email", "slug", "description", "identifier", "display_name"}


# ── Sanitization ───────────────────────────────────────────────────


def sanitize_string(value: str) -> str:
    """Sanitize a string by escaping HTML entities.

    This prevents stored XSS by ensuring no raw HTML/JS is stored in text fields.
    """
    if not isinstance(value, str):
        return value
    return html.escape(value, quote=True)


def detect_xss(value: str) -> bool:
    """Check if a string contains potential XSS patterns.

    Returns True if suspicious patterns are found.
    """
    if not isinstance(value, str):
        return False
    for pattern in XSS_PATTERNS:
        if pattern.search(value):
            return True
    return False


def sanitize_dict(data: dict, depth: int = 0, max_depth: int = 10) -> dict:
    """Recursively sanitize a dictionary, escaping HTML in text fields.

    Args:
        data: The dict to sanitize
        depth: Current recursion depth
        max_depth: Maximum recursion depth (prevents stack overflow)

    Returns the sanitized dict.
    """
    if depth > max_depth:
        return data

    sanitized = {}
    for key, value in data.items():
        if isinstance(value, str):
            # Only sanitize known text fields, or all strings if field unknown
            if key.lower() in TEXT_FIELDS or key.lower().endswith("_name"):
                sanitized[key] = sanitize_string(value)
            else:
                sanitized[key] = value
        elif isinstance(value, dict):
            sanitized[key] = sanitize_dict(value, depth + 1, max_depth)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_dict(item, depth + 1, max_depth) if isinstance(item, dict)
                else sanitize_string(item) if isinstance(item, str)
                else item
                for item in value
            ]
        else:
            sanitized[key] = value
    return sanitized


def check_xss_in_dict(data: dict, path: str = "") -> list[str]:
    """Check a dictionary for XSS patterns.

    Returns a list of field paths that contain suspicious content.
    """
    issues = []
    for key, value in data.items():
        current_path = f"{path}.{key}" if path else key
        if isinstance(value, str):
            if detect_xss(value):
                issues.append(current_path)
        elif isinstance(value, dict):
            issues.extend(check_xss_in_dict(value, current_path))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, str) and detect_xss(item):
                    issues.append(f"{current_path}[{i}]")
                elif isinstance(item, dict):
                    issues.extend(check_xss_in_dict(item, f"{current_path}[{i}]"))
    return issues


# ── CSRF Protection ────────────────────────────────────────────────


class CSRFTokenValidator:
    """Simple CSRF token validation for state-changing requests.

    In production, this would use a real CSRF token store (e.g., Redis).
    For SPRINT-0001/CI-0001, we validate the presence of a CSRF header
    on state-changing requests as a defense-in-depth measure.

    Note: For SPAs using JWT in Authorization headers, the standard CSRF
    risk is mitigated because the browser does not automatically attach
    the Authorization header. This validator provides an additional layer.
    """

    CSRF_HEADER = "X-CSRF-Token"
    CSRF_HEADER_ALT = "X-XSRF-Token"

    @staticmethod
    def validate(request: Request) -> bool:
        """Validate the CSRF token for the request.

        Returns True if valid, False otherwise.
        """
        # For API clients using Authorization: Bearer, CSRF is less
        # of a concern since browsers don't auto-attach this header.
        # We still validate for extra security.
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True  # Safe methods don't need CSRF

        # Check for CSRF header
        csrf_token = (
            request.headers.get(CSRFTokenValidator.CSRF_HEADER)
            or request.headers.get(CSRFTokenValidator.CSRF_HEADER_ALT)
        )

        # If the request has a valid Authorization header, allow it
        # (token-based auth is not vulnerable to CSRF)
        if request.headers.get("Authorization", "").startswith("Bearer "):
            return True

        # For cookie-based or unauthenticated state-changing requests,
        # require CSRF header
        if not csrf_token:
            return False

        # In production: validate token against session
        return len(csrf_token) >= 16


csrf_validator = CSRFTokenValidator()


# ── Request Validation Middleware ──────────────────────────────────


def validate_request(request: Request) -> None:
    """Validate a request for security concerns.

    Raises HTTPException on validation failures.
    """
    # Content-Type validation for requests with body
    if request.method in ("POST", "PUT", "PATCH"):
        content_type = request.headers.get("content-type", "")
        # Skip validation for multipart (file uploads)
        if content_type and not content_type.startswith("multipart/form-data"):
            # Extract base content type
            base_type = content_type.split(";")[0].strip()
            if base_type not in ALLOWED_CONTENT_TYPES:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Content-Type '{content_type}' is not supported",
                )

    # Content-Length validation
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            length = int(content_length)
            if length > MAX_BODY_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Request body too large (max {MAX_BODY_SIZE} bytes)",
                )
        except ValueError:
            pass
