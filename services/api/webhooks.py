"""Webhook framework — registration, delivery, HMAC signing, retries, idempotency, replay protection.

Events:
  - assessment.completed
  - finding.created
  - certification.issued

Delivery:
  - POST to registered URL with HMAC-SHA256 signature
  - X-Webhook-Signature header (signed with actual secret, not hash)
  - X-Webhook-Timestamp header (unix timestamp for freshness checks)
  - X-Webhook-Nonce header (unique UUID per delivery, prevents replay)
  - X-Idempotency-Key header for idempotent delivery
  - Retry: 3x exponential backoff (1s, 4s, 16s)
  - Audit logging: every attempt recorded in audit_events
  - Failure: recorded in webhook_deliveries with attempt_count and response_time_ms

Verification:
  - verify_webhook_signature(): constant-time HMAC comparison
  - verify_webhook_delivery(): full replay protection (signature + timestamp + nonce)
"""

import hashlib
import hmac
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx

from packages.shared import database


# Retry config — 3x exponential backoff
MAX_RETRIES = 3
RETRY_DELAYS = [1, 4, 16]  # seconds: 1s → 4s → 16s exponential backoff


def _sign_payload(payload: bytes, secret: str) -> str:
    """Generate HMAC-SHA256 signature for webhook payload."""
    mac = hmac.new(secret.encode(), payload, hashlib.sha256)
    return f"sha256={mac.hexdigest()}"


def register_webhook(name: str, url: str, events: list[str], org_id: str,
                     secret: str | None = None, is_active: bool = True) -> dict:
    """Register a new webhook endpoint.

    Args:
        name: Display name
        url: HTTPS URL to POST events to
        events: List of event types to subscribe to
        org_id: Owning organization
        secret: HMAC signing secret (auto-generated if not provided)
        is_active: Whether the webhook is active

    Returns:
        The created webhook record
    """
    import secrets as sec
    if not secret:
        secret = sec.token_hex(32)

    webhook_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    database.db_pool.execute(
        """INSERT INTO webhook_configs
           (id, tenant_id, org_id, name, url, events, is_active, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            webhook_id,
            org_id,
            org_id,
            name,
            url,
            json.dumps(events),
            1 if is_active else 0,
            now,
            now,
        ),
    )

    # Store secret hash and actual secret (for outgoing HMAC signing)
    secret_hash = hashlib.sha256(secret.encode()).hexdigest()
    database.db_pool.execute(
        "INSERT OR REPLACE INTO webhook_secrets (webhook_id, secret_hash, secret) VALUES (?, ?, ?)",
        (webhook_id, secret_hash, secret),
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM webhook_configs WHERE id = ?", (webhook_id,)
    )
    return dict(created) if created else {}


def get_webhook(webhook_id: str) -> dict | None:
    """Get a webhook by ID."""
    row = database.db_pool.fetch_one(
        "SELECT * FROM webhook_configs WHERE id = ?", (webhook_id,)
    )
    return dict(row) if row else None


def list_webhooks(org_id: str) -> list[dict]:
    """List all webhooks for an organization."""
    rows = database.db_pool.fetch_all(
        "SELECT * FROM webhook_configs WHERE org_id = ? ORDER BY created_at DESC",
        (org_id,),
    )
    return [dict(r) for r in rows]


def delete_webhook(webhook_id: str, org_id: str) -> bool:
    """Delete a webhook registration."""
    database.db_pool.execute(
        "DELETE FROM webhook_configs WHERE id = ? AND org_id = ?",
        (webhook_id, org_id),
    )
    database.db_pool.execute(
        "DELETE FROM webhook_secrets WHERE webhook_id = ?",
        (webhook_id,),
    )
    return True


def _get_webhook_secret(webhook_id: str) -> str | None:
    """Get the secret for a webhook (from hash, not recoverable — stored separately)."""
    # In practice, secrets should be stored in a vault
    # For now, we store them in the registration flow
    row = database.db_pool.fetch_one(
        "SELECT * FROM webhook_secrets WHERE webhook_id = ?", (webhook_id,)
    )
    return row["secret_hash"] if row else None


def deliver_event(event_type: str, payload: dict, org_id: str, sync: bool = False):
    """Deliver a webhook event to all registered webhooks.

    This is called synchronously but deliveries happen in background threads.
    When sync=True, deliveries happen inline without retries (for testing).
    """
    webhooks = database.db_pool.fetch_all(
        "SELECT * FROM webhook_configs WHERE org_id = ? AND is_active = 1",
        (org_id,),
    )

    for wh in webhooks:
        wh_dict = dict(wh)
        events = json.loads(wh_dict.get("events", "[]"))
        if event_type not in events:
            continue

        if sync:
            # Synchronous delivery — inline, no background thread, no retries
            _deliver_single(wh_dict, event_type, payload, retry=False)
        else:
            # Deliver in background
            thread = threading.Thread(
                target=_deliver_single,
                args=(wh_dict, event_type, payload),
                daemon=True,
            )
            thread.start()


def _deliver_single(webhook: dict, event_type: str, payload: dict, retry: bool = True):
    """Deliver a single webhook event with retries, idempotency, and audit logging.
    
    Args:
        webhook: Webhook config dict
        event_type: Event type string
        payload: Event payload dict
        retry: Whether to retry on failure (True for background, False for sync/test)
    """
    webhook_id = webhook["id"]
    url = webhook["url"]
    delivery_id = str(uuid.uuid4())
    idempotency_key = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    delivery_timestamp = str(int(time.time()))
    delivery_nonce = str(uuid.uuid4())

    # Get actual secret (not its hash) for HMAC signing
    secret_row = database.db_pool.fetch_one(
        "SELECT secret, secret_hash FROM webhook_secrets WHERE webhook_id = ?",
        (webhook_id,),
    )

    payload_bytes = json.dumps({
        "event": event_type,
        "webhook_id": webhook_id,
        "idempotency_key": idempotency_key,
        "timestamp": now,
        "data": payload,
    }).encode()

    # Generate HMAC signature using actual secret, NOT its hash
    signature = ""
    if secret_row and secret_row["secret"]:
        secret = secret_row["secret"]
        signature = _sign_payload(payload_bytes, secret)

    success = False
    last_error = None
    response_status = None
    response_time_ms = None
    attempt_count = 0

    max_attempts = MAX_RETRIES + 1 if retry else 1

    for attempt in range(max_attempts):
        attempt_count = attempt + 1
        attempt_start = time.time()
        try:
            with httpx.Client(timeout=10.0) as client:
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": "Atlas-Webhook/1.0",
                    "X-Webhook-ID": webhook_id,
                    "X-Webhook-Event": event_type,
                    "X-Delivery-ID": delivery_id,
                    "X-Idempotency-Key": idempotency_key,
                    "X-Webhook-Timestamp": delivery_timestamp,
                    "X-Webhook-Nonce": delivery_nonce,
                }
                if signature:
                    headers["X-Webhook-Signature"] = signature

                resp = client.post(url, content=payload_bytes, headers=headers)
                response_status = resp.status_code
                response_time_ms = int((time.time() - attempt_start) * 1000)

                if 200 <= resp.status_code < 300:
                    success = True
                    break
                else:
                    last_error = f"HTTP {resp.status_code}: {resp.text[:500]}"
        except Exception as e:
            last_error = str(e)
            response_time_ms = int((time.time() - attempt_start) * 1000)

        # Record each attempt as an audit event
        _log_webhook_audit(webhook_id, event_type, delivery_id, idempotency_key,
                           attempt_count, success, last_error, response_status)

        if attempt < max_attempts - 1 and retry:
            time.sleep(RETRY_DELAYS[attempt])

    # Record delivery
    database.db_pool.execute(
        """INSERT INTO webhook_deliveries
           (id, webhook_id, event_type, idempotency_key, payload, response_status,
            status, error_message, attempt_count, response_time_ms, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            delivery_id,
            webhook_id,
            event_type,
            idempotency_key,
            json.dumps(payload, default=str),
            response_status,
            "success" if success else "failed",
            last_error,
            attempt_count,
            response_time_ms,
            now,
        ),
    )

    # Log final result as audit event
    _log_webhook_audit(webhook_id, event_type, delivery_id, idempotency_key,
                       attempt_count, success, last_error, response_status,
                       final=True)

    # Update last_triggered_at
    if success:
        database.db_pool.execute(
            "UPDATE webhook_configs SET last_triggered_at = ? WHERE id = ?",
            (now, webhook_id),
        )


def _log_webhook_audit(webhook_id: str, event_type: str, delivery_id: str,
                       idempotency_key: str, attempt_count: int,
                       success: bool, last_error: str | None,
                       response_status: int | None, final: bool = False) -> None:
    """Log a webhook delivery attempt to audit_events."""
    from packages.shared.audit import audit_logger

    status = "success" if success else "failed"
    action = "webhook.delivered" if (success and final) else "webhook.attempt"

    audit_logger.log(
        action=action,
        user_id="system",
        resource_type="webhook_delivery",
        resource_id=delivery_id,
        new_value={
            "webhook_id": webhook_id,
            "event_type": event_type,
            "idempotency_key": idempotency_key,
            "attempt": attempt_count,
            "max_retries": MAX_RETRIES,
            "status": status,
            "response_status": response_status,
            "error": last_error,
            "final": final,
        },
        tenant_id=webhook_id,
    )


def get_deliveries(webhook_id: str, limit: int = 50) -> list[dict]:
    """Get delivery history for a webhook."""
    rows = database.db_pool.fetch_all(
        "SELECT * FROM webhook_deliveries WHERE webhook_id = ? ORDER BY created_at DESC LIMIT ?",
        (webhook_id, limit),
    )
    return [dict(r) for r in rows]


# ── Replay protection ─────────────────────────────────────────────

# In-memory nonce store: nonce → expiry (unix timestamp)
# Entries older than MAX_TIMESTAMP_AGE are pruned on each verification call.
_used_nonces: dict[str, float] = {}
MAX_TIMESTAMP_AGE = 300  # seconds (5 minutes)


def verify_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify an incoming webhook signature using constant-time comparison.

    Uses hmac.compare_digest() to prevent timing attacks.
    """
    expected = _sign_payload(payload, secret)
    return hmac.compare_digest(expected, signature)


def verify_webhook_delivery(
    payload: bytes,
    signature: str,
    secret: str,
    timestamp_header: str,
    nonce_header: str,
) -> tuple[bool, str]:
    """Verify an incoming webhook delivery with full replay protection.

    Checks:
      1. HMAC signature validity (constant-time comparison)
      2. Timestamp freshness (within MAX_TIMESTAMP_AGE seconds)
      3. Nonce uniqueness (rejects replays)

    Args:
        payload: Raw request body bytes
        signature: X-Webhook-Signature header value
        secret: Shared webhook secret (plaintext)
        timestamp_header: X-Webhook-Timestamp header value (unix timestamp string)
        nonce_header: X-Webhook-Nonce header value (UUID string)

    Returns:
        (valid: bool, reason: str) — reason is empty on success, explains rejection otherwise
    """
    # 1. Verify HMAC signature with constant-time comparison
    if not verify_webhook_signature(payload, signature, secret):
        return False, "invalid_signature"

    # 2. Verify timestamp freshness
    try:
        ts = float(timestamp_header)
    except (TypeError, ValueError):
        return False, "invalid_timestamp"

    now = time.time()
    age = now - ts
    if abs(age) > MAX_TIMESTAMP_AGE:
        return False, f"timestamp_expired: {abs(age):.0f}s old (max {MAX_TIMESTAMP_AGE}s)"

    # 3. Prune expired nonces and check for replay
    _prune_expired_nonces(now)
    if nonce_header in _used_nonces:
        return False, "nonce_reused"

    # Record nonce with expiry
    _used_nonces[nonce_header] = ts + MAX_TIMESTAMP_AGE
    return True, ""


def _prune_expired_nonces(now: float) -> None:
    """Remove nonces whose expiry time has passed."""
    expired = [n for n, exp in _used_nonces.items() if exp <= now]
    for n in expired:
        del _used_nonces[n]


def _reset_nonce_store() -> None:
    """Clear the in-memory nonce store (for testing)."""
    _used_nonces.clear()
