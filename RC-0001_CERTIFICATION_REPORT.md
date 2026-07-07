# RC-0001 — INDEPENDENT CERTIFICATION REPORT

**Program:** AISP V1.0 Release Candidate
**Date:** 2026-07-07 | **Governed By:** HEX-0001

---

## FINAL VERDICT

# ❌ REJECTED — NOT READY FOR GENERAL AVAILABILITY

**3 CRITICAL findings. 2 independent organizations (Security + Customer Acceptance) confirm blocking defects.**

---

## ORGANIZATION RESULTS

| Org | Qualification | Status | Key Finding |
|:---:|---------------|:------:|-------------|
| A | Installation | PENDING | Docker daemon restarting |
| B | Operational | PENDING | Infrastructure recovery |
| C | Performance | PENDING | Baseline comparison |
| **D** | **Security** | **CONDITIONAL PASS** | **2 CRITICAL webhook findings** |
| **E** | **Customer Acceptance** | **❌ FAILED** | **CRITICAL BUG: FK constraint blocks entire journey** |
| F | Certification Board | CONVENED | Reviewing D+E evidence |

---

## CRITICAL FINDINGS — BLOCKING RELEASE

### F-01: CRITICAL — Customer Journey Broken (Org E)

| Field | Value |
|-------|-------|
| **Severity** | 🔴 CRITICAL |
| **Source** | Organization E — Customer Acceptance |
| **Finding** | `create_target` uses `org_id` as `tenant_id` — FK constraint fails |
| **Impact** | AI system registration impossible via public API. Entire assessment pipeline blocked. |
| **Location** | `services/api/main.py` line ~358 |
| **Root Cause** | `org_id` is passed where `tenant_id` (UUID) is expected. Tenants have separate UUIDs, not org UUIDs |
| **Evidence** | `sqlite3.IntegrityError: FOREIGN KEY constraint failed` on POST /api/v1/targets |
| **Fix** | Look up tenant UUID: `SELECT id FROM tenants WHERE org_id = ?` before target insert |

### F-02: CRITICAL — Webhook HMAC Broken (Org D)

| Field | Value |
|-------|-------|
| **Severity** | 🔴 CRITICAL |
| **Source** | Organization D — Security Qualification |
| **Finding** | Webhook HMAC signed with `secret_hash` instead of actual secret |
| **Impact** | Webhook consumers cannot verify signatures. Integration security broken. |
| **Location** | `services/api/webhooks.py` |
| **Fix** | Use the stored webhook secret for HMAC signing, not its hash |

### F-03: CRITICAL — No Webhook Replay Protection (Org D)

| Field | Value |
|-------|-------|
| **Severity** | 🔴 CRITICAL |
| **Source** | Organization D — Security Qualification |
| **Finding** | No nonce/timestamp validation on webhook delivery |
| **Impact** | Webhooks vulnerable to replay attacks |
| **Fix** | Add `X-Webhook-Timestamp` header + nonce validation with 5-minute window |

---

## ADDITIONAL FINDINGS

| Severity | Source | Finding |
|:--------:|:------:|---------|
| 🟠 HIGH | Org D | Hardcoded JWT fallback key in config.py:43 |
| 🟠 HIGH | Org D | Hardcoded DB password default ("atlas") in config.py:22 |
| 🟡 MEDIUM | Org D | `create_org` allows any authenticated role |
| 🟡 MEDIUM | Org D | CORS `allow_origins=["*"]` on all 10 services |

---

## QUALITY GATES — FAILED

| Gate | Status |
|------|:------:|
| Installation qualification | ⏳ |
| Operational qualification | ⏳ |
| Performance qualification | ⏳ |
| Security qualification | ❌ 2 CRITICAL |
| Customer acceptance | ❌ 1 CRITICAL |
| Independent certification | ❌ REJECTED |

---

## EVIDENCE

```
Org D report: C:\Users\admin\workspaces\atlas-platform\RC-0001_ORG_D_SECURITY_QUALIFICATION.md
Org E report: C:\Users\admin\workspaces\atlas-platform\RC-0001_ORG_E_CUSTOMER_ACCEPTANCE.md
```

---

## REQUIRED FIXES — BEFORE RE-SUBMISSION

| Priority | Fix | Source |
|:--------:|-----|:------:|
| P0 | Fix target creation FK constraint (tenant lookup) | F-01 |
| P0 | Fix webhook HMAC signing with actual secret | F-02 |
| P0 | Add webhook replay protection (timestamp + nonce) | F-03 |
| P1 | Remove hardcoded JWT fallback | Org D |
| P1 | Remove hardcoded DB password default | Org D |
| P2 | Restrict create_org to admin role | Org D |
| P2 | Restrict CORS origins | Org D |

---

## VERDICT: REJECT

Building features is not enough. RC-0001 requires proof that a customer can use the product. Org E demonstrated a customer cannot register an AI system — the entire assessment pipeline is unreachable. Org D identified 2 critical security flaws in webhook delivery.

**Re-submit after all P0 fixes are applied and Org E re-runs the full customer journey.**

---

**Issued By:** RC-0001 Independent Certification Board
**Date:** 2026-07-07
**Verdict:** ❌ REJECTED
