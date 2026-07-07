# RC-0001 RETEST — Org D: Security Re-qualification

**Date:** 2026-07-07 | **Retest Verdict:** ❌ **STILL BLOCKED** — 1 P0 remains, 2 HIGH remain

---

## EXECUTIVE SUMMARY

Org D's 3 P0 and 2 HIGH findings were re-audited. **P0 #2 (HMAC) and P0 #3 (Replay) are CLOSED** — fixes verified correct via code review and runtime testing. **P0 #1 (FK constraint) is PARTIALLY FIXED** — the target-creation path (F-01 in main.py) was fixed, but the same `org_id`-as-`tenant_id` pattern persists in `webhooks.py` registration and audit logging. Both HIGH findings remain unresolved.

---

## P0 FINDINGS — STATUS

### P0-F02: Webhook HMAC Signing (CRITICAL) → ✅ CLOSED

| Field | Value |
|-------|-------|
| **Previous** | `_deliver_single()` signed with `secret_hash` (SHA-256 of secret), not the actual secret. Consumers could not verify signatures. |
| **Fix** | `register_webhook()` now stores BOTH `secret` and `secret_hash` in `webhook_secrets`. `_deliver_single()` fetches `secret_row["secret"]` and passes the plaintext secret to `_sign_payload()`. |
| **Verification** | Runtime test confirms: `HMAC(secret)` ≠ `HMAC(hash_of_secret)`. Signature verification correctly rejects hash-based signatures. Constant-time comparison via `hmac.compare_digest()`. |
| **Status** | ✅ **CLOSED** |

### P0-F03: Webhook Replay Protection (CRITICAL) → ✅ CLOSED

| Field | Value |
|-------|-------|
| **Previous** | No nonce/timestamp validation on webhook delivery. Replay attacks possible. |
| **Fix** | `verify_webhook_delivery()` implements 3-layer protection: (1) HMAC signature using `hmac.compare_digest()`, (2) timestamp freshness within 300s window (`MAX_TIMESTAMP_AGE`), (3) nonce dedup with in-memory store and expiry pruning. |
| **Verification** | Runtime test confirms: fresh/valid timestamps pass, expired (>300s) rejected, future (>300s) rejected, invalid formats rejected. First nonce use passes, replay of same nonce correctly rejected, new nonces pass. |
| **Status** | ✅ **CLOSED** |

### P0-F01: FK Constraint (org_id-as-tenant_id) (CRITICAL) → ⚠️ **PARTIALLY CLOSED**

| Field | Value |
|-------|-------|
| **Previous** | `create_target` in `main.py:~358` passed `org_id` as `tenant_id` — FK constraint failed. |
| **Fix (applied)** | `main.py` lines 365-378 now does `SELECT id FROM tenants WHERE org_id = ?` with auto-create fallback. ✅ |
| **Remaining** | **Same pattern in two other locations:** |
| **R1** | `webhooks.py:77` — `register_webhook()` inserts `(webhook_id, org_id, org_id, ...)` mapping `org_id` to `tenant_id` column. This is the identical bug pattern, just in the webhook registration path instead of target creation. |
| **R2** | `webhooks.py:299` — `_log_webhook_audit()` passes `tenant_id=webhook_id` — a different but equally wrong pattern (webhook UUID as tenant UUID). |
| **Status** | ⚠️ **PARTIALLY CLOSED** — F-01 target path fixed; **R1 + R2 remain OPEN** |

---

## HIGH FINDINGS — STATUS

### H-01: Hardcoded JWT Fallback (HIGH) → ❌ STILL OPEN

| Field | Value |
|-------|-------|
| **Location** | `config.py:43-44` |
| **Finding** | `_JWT_DEFAULT: str = "7e478bc6c70a88b3bd732cac15e22b55524ed00cb61e9499ae2b5c0e12647b3d"` followed by `JWT_SECRET: str = os.getenv("JWT_SECRET", _JWT_DEFAULT)` |
| **Risk** | If `JWT_SECRET` env var is not set in production, all JWTs are signed with this known key — total auth bypass. |
| **Mitigation** | Comment says "for local development ONLY" but that's documentation, not enforcement. |
| **Status** | ❌ **STILL OPEN** — hardcoded fallback unchanged |

### H-02: Hardcoded DB Password (HIGH) → ❌ STILL OPEN

| Field | Value |
|-------|-------|
| **Location** | `config.py:22` |
| **Finding** | `DB_PASSWORD: str = os.getenv("DB_PASSWORD", "atlas")` — default password is `"atlas"` |
| **Risk** | If `DB_PASSWORD` env var is not set in production, database accessible with trivial password. |
| **Status** | ❌ **STILL OPEN** — hardcoded default unchanged |

---

## VERIFICATION METHODOLOGY

Runtime test script `_retest_p0_verification.py` executed and passed all HMAC + replay tests:
- **Test 1:** HMAC(secret) ≠ HMAC(hash_of_secret) — confirms actual secret used
- **Test 2:** Timestamp freshness window (300s) — fresh passes, expired rejects, invalid rejects
- **Test 3:** Nonce dedup — first use passes, replay rejects, new passes
- **Test 4:** FK constraint patterns — F-01 (main.py) fixed; R1+R2 (webhooks.py) still open
- **Test 5:** Hardcoded secrets — both still present
- **Test 6:** Constant-time comparison — tampered payloads correctly rejected

---

## UPDATED FINDING SUMMARY

| Severity | Count | Findings | Status |
|:--------:|:-----:|----------|:------:|
| 🔴 CRITICAL | 3 | F-01 (FK), F-02 (HMAC), F-03 (Replay) | 2 CLOSED, 1 PARTIAL |
| 🟠 HIGH | 2 | H-01 (JWT), H-02 (DB password) | 2 STILL OPEN |
| 🟡 MEDIUM | 2 | create_org role, CORS origins | Not rechecked (out of scope) |

---

## REQUIRED ACTIONS BEFORE RE-SUBMISSION

| Priority | Action | Location |
|:--------:|--------|----------|
| **P0** | Fix `register_webhook()`: look up tenant UUID via `SELECT id FROM tenants WHERE org_id = ?` instead of using `org_id` directly | `webhooks.py:77` |
| **P0** | Fix `_log_webhook_audit()`: pass actual `tenant_id` from the webhook's org, not `webhook_id` | `webhooks.py:299` |
| **P1** | Remove hardcoded JWT fallback: require `JWT_SECRET` env var at startup or generate a random key per-instance with loud warning | `config.py:43-44` |
| **P1** | Remove hardcoded DB password default: require `DB_PASSWORD` env var at startup or reject with clear error | `config.py:22` |

---

## VERDICT: ❌ NOT READY — 1 P0 + 2 HIGH remain open

Two of three P0 fixes verified correct (HMAC + replay). The FK constraint fix was applied to target creation but missed the identical pattern in webhook registration and audit logging. Both HIGH findings are untouched. Re-submit after the remaining P0 items (R1, R2) are fixed.
