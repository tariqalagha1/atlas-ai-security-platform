# AISP Platform — Production Deployment Checklist

**Version:** v1.0 | **Certification:** RC-0001 ✅ | **Date:** 2026-07-07

---

## PRE-DEPLOYMENT (Before touching production)

### 1. Secrets & Configuration
- [ ] Generate fresh production secrets: `python3 scripts/gen_keys.py`
- [ ] Copy `.env.production.template` → `.env.production`, fill all values
- [ ] Set `JWT_SECRET` to 128-char hex (64 bytes) — minimum 32 bytes per RFC 7518
- [ ] Set `DB_PASSWORD` to 64-char hex (32 bytes)
- [ ] Set `REDIS_PASSWORD` to 48-char hex (24 bytes)
- [ ] Set `WEBHOOK_SECRET` to 64-char hex (32 bytes) — used for HMAC-SHA256 signing
- [ ] Set `API_ENCRYPTION_KEY` to 64-char hex (32 bytes)
- [ ] Set strong `GRAFANA_PASSWORD` (48+ chars)
- [ ] Set `VAULT_DEV_TOKEN` (64 chars) — use Vault auto-unseal in production
- [ ] Configure real SMTP credentials (not mailhog):
  - `SMTP_HOST`, `SMTP_PORT` (587 for TLS), `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`
- [ ] Set `SLACK_WEBHOOK_URL` for alert notifications (optional but recommended)
- [ ] Rotate all secrets from any staging/dev environments
- [ ] Store `.env.production` in a secure vault (Hashicorp Vault, AWS Secrets Manager, etc.)
- [ ] Verify `.env.production` is in `.gitignore` — never commit to version control

### 2. Infrastructure Prerequisites
- [ ] Docker Engine ≥ 24.0 installed on target host
- [ ] Docker Compose ≥ v2.20 installed
- [ ] Minimum resources: 4 CPU cores, 8 GB RAM, 20 GB free disk
- [ ] Network: ports 80, 443, 3000, 3333, 4000-4006, 4100-4103, 4222, 5432, 6379, 8007, 8080, 8200, 9090 available
- [ ] Firewall configured to allow required inbound ports (minimum: 80, 443, 3333)
- [ ] DNS records pointing to production host
- [ ] TLS certificates ready (or Let's Encrypt auto-provisioning via Traefik)

### 3. Database Preparation
- [ ] Verify all 15 migration files present in `infra/migrations/` (000-015)
- [ ] Verify rollback scripts exist for all migrations
- [ ] Verify seed data ready in `infra/seeds/001_seed_data.sql`
- [ ] Database backup strategy confirmed (pg_dump schedule)
- [ ] Point-in-time recovery (PITR) configured for PostgreSQL
- [ ] Verify `POSTGRES_PASSWORD` ≠ development defaults

### 4. Service Health Verification
- [ ] All 19 services have health check definitions in docker-compose.yml
- [ ] Python services (auth, api, monitoring, gateway, evidence, assessment, security, targets, orgs, users): `/health` endpoint implemented
- [ ] Node.js stub services (sdt-stub, hermes-stub, mdn-stub, evidence-stub): `/health` endpoint in index.js
- [ ] Infrastructure services (postgres, redis, nats, prometheus, loki, vault, traefik, grafana): built-in health endpoints
- [ ] ⚠️ **Node services (tenant, worker, notification, health, config): source code pending — Docker build will fail without index.js and package.json**

### 5. Security Verification
- [ ] JWT_SECRET ≥ 32 bytes (currently 64 bytes hex = 128 chars) ✅
- [ ] No hardcoded secrets in source code (RC-0001 HIGH finding addressed)
- [ ] Webhook HMAC-SHA256 signing enabled with replay protection (RC-0001 P0 fixed) ✅
- [ ] CORS origins restricted to production domains (Wave-4 P2 item)
- [ ] Traefik enforced HTTPS redirect (HTTP → HTTPS) configured
- [ ] Vault auto-unseal configured for production

---

## DEPLOYMENT (Execute in order)

### Phase 1: Infrastructure Bootstrap
- [ ] `docker compose --env-file .env.production up -d postgres redis event-bus`
- [ ] Wait for all 3 services to show `healthy`:
  ```bash
  docker compose ps postgres redis event-bus
  ```
- [ ] Verify database connectivity:
  ```bash
  docker compose exec postgres pg_isready -U aisp -d aisp_platform
  ```
- [ ] Verify Redis connectivity:
  ```bash
  docker compose exec redis redis-cli -a "$REDIS_PASSWORD" ping
  ```

### Phase 2: Run Migrations
- [ ] Apply all migrations:
  ```bash
  DATABASE_URL=postgresql://aisp:$DB_PASSWORD@localhost:5432/aisp_platform node infra/migrate.js up
  ```
- [ ] Verify migration status:
  ```bash
  DATABASE_URL=postgresql://aisp:$DB_PASSWORD@localhost:5432/aisp_platform node infra/migrate.js status
  ```
- [ ] All 15 migrations show `APPLIED`

### Phase 3: Core Services
- [ ] Start auth service and verify health:
  ```bash
  docker compose --env-file .env.production up -d auth
  curl http://localhost:4001/health
  ```
- [ ] Start API gateway and verify health:
  ```bash
  docker compose --env-file .env.production up -d api
  curl http://localhost:4000/health
  ```
- [ ] Verify auth token endpoint:
  ```bash
  curl -X POST http://localhost:4000/api/v1/auth/token \
    -H "Content-Type: application/json" \
    -d '{"username":"admin","password":"test"}'
  ```

### Phase 4: Remaining Application Services
- [ ] Start all remaining services:
  ```bash
  docker compose --env-file .env.production up -d
  ```
- [ ] ⚠️ **Note: tenant, worker, notification, health, config services will fail to build** (missing source code — flagged in CI-0002 certification report). These are scheduled for Wave-4.
- [ ] Wait for all services to stabilize (60-90 seconds)
- [ ] Run full health sweep:
  ```bash
  for port in 4000 4001 4100 4101 4102 4103 8007; do
    echo -n "Port $port: " && curl -s -o /dev/null -w "%{http_code}" http://localhost:$port/health
  done
  ```

### Phase 5: Observability Stack
- [ ] Verify Prometheus: `curl http://localhost:9090/-/healthy`
- [ ] Verify Loki: `curl http://localhost:3100/ready`
- [ ] Verify Grafana: `curl http://localhost:3333/api/health`
- [ ] Login to Grafana at `http://localhost:3333` (admin / GRAFANA_PASSWORD)
- [ ] Import pre-configured dashboards from `infra/grafana/dashboards/`

### Phase 6: Gateway & Routing
- [ ] Verify Traefik dashboard: `curl http://localhost:8080/ping`
- [ ] Verify frontend: `curl http://localhost:3000`
- [ ] Test HTTPS redirect: `curl -I http://localhost` should return 301/302 → https://
- [ ] Verify Traefik dashboard at `http://localhost:8080/dashboard/`

### Phase 7: Smoke Tests
- [ ] Run Org E customer journey (8 steps, all must pass):
  ```bash
  # 1. Create tenant → 2. Create user → 3. Login → 4. Create assessment →
  # 5. Add target → 6. Run assessment → 7. View findings → 8. Generate report
  ```
- [ ] Verify webhook delivery with HMAC-SHA256 signature
- [ ] Verify webhook replay protection (timestamp freshness + nonce uniqueness)
- [ ] Run performance baseline: `python3 services/perf_qual_orgc.py`

---

## POST-DEPLOYMENT VERIFICATION

### Health Checks
- [ ] All services report `healthy` in `docker compose ps`
- [ ] No services in restart loop (`docker compose logs --tail=20 | grep -i error`)
- [ ] Database migrations verified: `SELECT * FROM _migrations ORDER BY id;`
- [ ] Grafana dashboards populated with data (wait 5 minutes for metrics collection)

### Security Verification
- [ ] `curl http://localhost:4000/health` — accessible (internal health)
- [ ] Public endpoints enforce HTTPS via Traefik
- [ ] JWT token generation and validation works
- [ ] Webhook signature verification passes
- [ ] No default/hardcoded credentials in use

### Performance Verification
- [ ] API latency < 50ms (p95) at `/health`
- [ ] API latency < 200ms (p95) at assessment endpoints (RC-0001 baseline)
- [ ] Worker queue throughput ≥ 30K ops/sec
- [ ] Database query times < 100ms for all endpoints

### Backup Verification
- [ ] Schedule automated pg_dump (cron: `0 2 * * *`)
- [ ] Test restore procedure:
  ```bash
  docker compose exec -T postgres pg_dump -U aisp aisp_platform > backup_$(date +%Y%m%d).sql
  ```
- [ ] Verify backup file integrity (non-zero, valid SQL)

---

## KNOWN ISSUES & WARNINGS

| Issue | Severity | Status | Workaround |
|-------|:--------:|--------|------------|
| Node.js service source code missing (tenant, worker, notification, health, config) | HIGH | Wave-4 | Exclude from docker compose or add source |
| Hardcoded JWT fallback in config.py (Wave-4 P1) | HIGH | Open | Remove before exposing to internet |
| Hardcoded DB password in config.py (Wave-4 P1) | HIGH | Open | Remove before exposing to internet |
| CORS origins wildcard (Wave-4 P2) | MEDIUM | Open | Restrict to known domains |
| Frontend Next.js build not validated (Wave-4 P2) | LOW | Open | Run `next build` |
| Auth service may fail on clean install (RC-0001 P1) | LOW | Open | Retry auth Docker build |

---

## ROLLBACK PLAN

If deployment fails:

1. **Stop all services:**
   ```bash
   docker compose down
   ```

2. **Rollback migrations (if applied):**
   ```bash
   DATABASE_URL=postgresql://aisp:$DB_PASSWORD@localhost:5432/aisp_platform node infra/migrate.js down
   ```

3. **Restore from backup:**
   ```bash
   docker compose up -d postgres
   docker compose exec -T postgres psql -U aisp -d aisp_platform < backup.sql
   ```

4. **Redeploy previous version:**
   ```bash
   git checkout <previous-tag>
   docker compose --env-file .env.production up -d --build
   ```

---

## CERTIFICATION REFERENCES

- **RC-0001:** Final certified — all P0 defects resolved (2026-07-07)
- **Wave-3:** Production hardening — JWT, webhooks, performance baseline (2026-07-07)
- **CI-0001:** Core services certified
- **CI-0002:** Monitoring service certified
- **VP-0001:** Vulnerability assessment complete

---

**Checklist Owner:** DevOps / Platform Team
**Last Updated:** 2026-07-07
**Next Review:** Post Wave-4 deployment
