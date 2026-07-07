# AISP Platform — Database Schema

## Entity-Relationship

```
tenants ──1:N── tenant_members ──N:1── users
   │                                       │
   │ 1:N                                   │ 1:N
   ├── targets                             ├── sessions
   ├── assessments ──1:N── findings        ├── api_keys
   ├── schedules                           ├── notifications
   ├── webhooks ──1:N── webhook_deliveries ├── notification_preferences
   ├── notifications                       └── audit_events (actor)
   └── audit_events (tenant)
                       │
                  findings ──1:N── evidence_refs
```

## Design Decisions

- **UUID v7** for all PKs — time-sortable, B-tree friendly, no sequential ID leaks
- **JSONB config** on every table — extensibility without schema migrations
- **RLS** — tenant isolation enforced at database level, not application layer
- **Soft deletes** (`deleted_at`) on core entities — audit trail, recovery
- **`updated_at` triggers** — automatic timestamp management
- **Partial indexes** (`WHERE deleted_at IS NULL`) — query performance on active records
