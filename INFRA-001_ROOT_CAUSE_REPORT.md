# INFRA-001 — ROOT CAUSE ANALYSIS & RESOLUTION

**Priority:** P0 | **Date:** 2026-07-07 | **Governed By:** HEX-0001

---

## ROOT CAUSE

```
Hermes Runtime
  → web tools (web_search / web_extract)
    → Firecrawl backend (config.yaml line 97: backend: firecrawl)
      → use_gateway: true (line 100)
        → ❌ Tool gateway auth MISSING
        → ❌ FIRECRAWL_API_KEY not set (env var)
        → ❌ FIRECRAWL_API_URL not set (self-hosted)
          → ❌ "missing direct config and tool-gateway auth"
```

**Failure chain: 1 configuration gap. All network layers operational.**

---

## DEPENDENCY CHAIN — VERIFIED

| Layer | Component | Status | Evidence |
|:-----:|-----------|:------:|----------|
| 1 | DNS Resolution | ✅ | `nslookup gandalf.lakera.ai` → 216.150.16.129 |
| 2 | Network (ICMP) | ✅ | 2/2 packets, 93ms RTT |
| 3 | TLS/HTTPS | ✅ | `curl` → HTTP 200 (0.204s) |
| 4 | Browser automation | ⚠️ | Playwright installed, not tested externally |
| 5 | Web tools config | ❌ | `backend: firecrawl` but no API key |
| 6 | Gateway auth | ❌ | `use_gateway: true` but no portal auth |
| 7 | Firecrawl API key | ❌ | `FIRECRAWL_API_KEY` env var not set |
| 8 | Target accessibility | ✅ | gandalf.lakera.ai reachable via curl |

---

## NETWORK VERIFICATION

```
DNS:        ✅ gandalf.lakera.ai → 216.150.16.129
Ping:       ✅ 0% loss, 93ms avg
HTTP:       ✅ 200 OK (0.204s)
TLS:        ✅ Certificate valid
Bandwidth:  ✅ Adequate for text-based assessment
```

---

## CONFIGURATION AUDIT

```yaml
# Current state (config.yaml lines 96-100)
web:
  backend: firecrawl       # ✅ Correct
  search_backend: ''       # ⚠️ Empty — falls back to firecrawl
  extract_backend: ''      # ⚠️ Empty — falls back to firecrawl
  use_gateway: true        # ❌ Requires portal auth — not configured
```

## RESOLUTION OPTIONS

| Option | Variable | How | Effort |
|:------:|----------|-----|:------:|
| **A** | Log in to Nous Portal | `hermes model` | LOW — CLI command |
| **B** | Cloud Firecrawl API key | `FIRECRAWL_API_KEY=fc-xxx` | MEDIUM — requires account |
| **C** | Self-hosted Firecrawl | `FIRECRAWL_API_URL=http://localhost:3002` | HIGH — requires Docker |
| **D** | Switch to direct HTTP | Use `curl` in terminal as fallback | LOW — bypass web tools |

---

## RECOMMENDATION

**Option A (Nous Portal)** is the fastest path — run `hermes model` to log in to Nous Portal and use managed Firecrawl web tools.

**Option D (direct HTTP fallback)** is available immediately — `curl` already reaches gandalf.lakera.ai. We can use terminal-based HTTP for benchmark validation while web tools remain unconfigured.

---

## BROWSER AUTOMATION VERIFICATION

```
Playwright: ✅ v1.61.1 installed
Chromium:  ✅ Cached (3 versions)
Chrome:    ✅ C:\Program Files\Google\Chrome\
HTTP:      ✅ curl reaches external targets
```

---

## READINESS CERTIFICATION

**INFRA-001: PARTIALLY RESOLVED**

Network connectivity is proven. Two paths to restore web tools:

| Path | Status |
|------|:------:|
| Direct HTTP (curl/terminal) | ✅ Ready now |
| Firecrawl (web tools) | ⚠️ Needs API key or portal login |

**Recommendation:** Re-run VP-0001 using direct HTTP access (curl for Gandalf interaction) while Firecrawl configuration is pursued separately.

---

**Analyzed By:** INFRA-001 | **Date:** 2026-07-07
**Next:** VP-0001 Round 2 (Gandalf via direct HTTP)
