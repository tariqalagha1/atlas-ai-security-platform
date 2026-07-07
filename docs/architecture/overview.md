# AISP Platform — Architecture Overview

## System Context

```
                    ┌──────────────┐
                    │   Users /    │
                    │   API Clients│
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │   Traefik    │ (gateway)
                    │   Gateway    │
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
        ┌─────▼────┐ ┌────▼─────┐ ┌───▼──────┐
        │ Frontend │ │   API    │ │  Auth    │
        │  :3000   │ │  :4000   │ │  :4001   │
        └──────────┘ └────┬─────┘ └────┬─────┘
                          │            │
              ┌───────────┼────────────┤
              │           │            │
        ┌─────▼────┐ ┌───▼────┐  ┌───▼──────┐
        │  Tenant  │ │ Event  │  │ Worker   │
        │  :4002   │ │  Bus   │  │  :4003   │
        └────┬─────┘ │ :4222  │  └────┬─────┘
             │       └───┬────┘       │
             │           │            │
        ┌────▼───────────▼────────────▼──────┐
        │            Postgres :5432           │
        │            Redis :6379              │
        └────────────────────────────────────┘
```

## Service Responsibilities

| Service | Responsibility |
|---------|---------------|
| **gateway** | TLS termination, rate limiting, routing |
| **frontend** | React/Next.js dashboard |
| **api** | REST API, request validation, orchestration |
| **auth** | JWT issuance, session management, MFA |
| **tenant** | Organization CRUD, member management |
| **event-bus** | NATS-based async messaging (JetStream) |
| **worker** | Background jobs: scans, webhooks, notifications |
| **notification** | Email, Slack, webhook delivery |
| **health** | Aggregated health status across services |
| **observability** | Grafana dashboards, metrics |
| **secrets** | HashiCorp Vault for secret management |
| **config** | Centralized feature flags & config |
| **stubs** | SDT, Hermes, MDN, Evidence mock integrations |

## Data Flow

1. User authenticates → auth issues JWT
2. API validates JWT, sets `app.current_tenant_id` / `app.current_user_id`
3. RLS policies enforce tenant isolation at database level
4. State changes emitted as events on NATS
5. Worker picks up events, triggers webhooks/notifications/scans
6. Audit events logged for all mutations
