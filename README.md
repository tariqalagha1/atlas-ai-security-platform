# AISP Platform

Autonomous Intelligence & Security Platform — a multi-tenant security assessment and vulnerability management system.

## Architecture

```
atlas-platform/
├── services/           # 14 microservices
│   ├── auth/           # Authentication & authorization
│   ├── tenant/         # Multi-tenant management
│   ├── api/            # REST API gateway
│   ├── frontend/       # Next.js dashboard
│   ├── event-bus/      # NATS messaging
│   ├── worker/         # Background job processor
│   ├── notification/   # Email/Slack/webhook notifications
│   ├── health/         # Health monitoring
│   ├── observability/  # Grafana dashboards
│   ├── config/         # Centralized configuration
│   ├── sdt-stub/       # SDT integration stub
│   ├── hermes-stub/    # Hermes agent stub
│   ├── mdn-stub/       # MDN stub
│   └── evidence-stub/  # Evidence store stub
├── packages/           # Shared libraries
│   ├── shared/         # Common utilities & types
│   ├── db/             # Database client & queries
│   └── config/         # Configuration helpers
├── infra/              # Infrastructure
│   ├── migrations/     # SQL migrations (000-015)
│   ├── seeds/          # Seed data
│   ├── nginx/          # Nginx configs
│   ├── prometheus/     # Prometheus config
│   ├── grafana/        # Grafana dashboards & datasources
│   ├── traefik/        # Traefik reverse proxy config
│   └── schema.sql      # Complete DDL reference
└── docs/               # Documentation
```

## Database

15 tables with UUID v7 primary keys, RLS policies, JSONB config columns, and full indexing:

| # | Table | Purpose |
|---|-------|---------|
| 1 | tenants | Multi-tenant organizations |
| 2 | users | User accounts |
| 3 | tenant_members | User-tenant role assignments |
| 4 | sessions | Authentication sessions |
| 5 | api_keys | API authentication keys |
| 6 | targets | Assessment targets (hosts, repos, etc.) |
| 7 | assessments | Security assessments |
| 8 | findings | Vulnerability findings |
| 9 | evidence_refs | Evidence storage references |
| 10 | schedules | Scheduled assessment configs |
| 11 | webhooks | Outbound webhook configs |
| 12 | webhook_deliveries | Webhook delivery logs |
| 13 | notifications | User notifications |
| 14 | notification_preferences | Per-user notification settings |
| 15 | audit_events | Audit trail |

## Quick Start

```bash
# Start all 18 services
docker compose up -d

# Check service health
docker compose ps

# Apply migrations
docker compose exec api node infra/migrate.js up

# Re-seed database
docker compose exec postgres psql -U aisp -d aisp_platform -f /docker-entrypoint-initdb.d/../seeds/001_seed_data.sql

# Access services
# Frontend: http://localhost:3000
# API:      http://localhost:4000
# Grafana:  http://localhost:3333 (admin/admin)
# Traefik:  http://localhost:8080
```

## Default Credentials

| User | Email | Password | Role |
|------|-------|----------|------|
| Platform Admin | admin@aisp.local | admin123! | superadmin |
| Demo Admin | demo@aisp.local | admin123! | admin |
| Demo Analyst | analyst@aisp.local | admin123! | analyst |
| Demo Viewer | viewer@aisp.local | admin123! | viewer |

## Services & Ports

| Service | Port | Type |
|---------|------|------|
| API Gateway | 4000 | Internal |
| Auth | 4001 | Internal |
| Tenant | 4002 | Internal |
| Worker | 4003 | Internal |
| Notification | 4004 | Internal |
| Health | 4005 | Internal |
| Config | 4006 | Internal |
| Frontend | 3000 | Public |
| Gateway (Traefik) | 80/443 | Public |
| Postgres | 5432 | Internal |
| Redis | 6379 | Internal |
| NATS | 4222 | Internal |
| Grafana | 3333 | Public |
| Prometheus | 9090 | Internal |
| Vault | 8200 | Internal |
| SDT Stub | 4100 | Internal |
| Hermes Stub | 4101 | Internal |
| MDN Stub | 4102 | Internal |
| Evidence Stub | 4103 | Internal |
