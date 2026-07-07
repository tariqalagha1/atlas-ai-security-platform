# AISP Platform — Operations Guide

## Local Development

```bash
# Install dependencies
npm install

# Start infrastructure only
docker compose up -d postgres redis event-bus

# Run migrations
docker compose exec postgres psql -U aisp -d aisp_platform -f /docker-entrypoint-initdb.d/001_tenants.sql
# (repeat for 002–015, or use the node migration runner)

# Start all services
docker compose up -d

# View logs
docker compose logs -f api worker

# Restart a service
docker compose restart api

# Full teardown
docker compose down -v
```

## Database Operations

```bash
# Connect to database
docker compose exec postgres psql -U aisp -d aisp_platform

# Run seed data
docker compose exec -T postgres psql -U aisp -d aisp_platform < infra/seeds/001_seed_data.sql

# Backup
docker compose exec postgres pg_dump -U aisp aisp_platform > backup.sql

# Restore
docker compose exec -T postgres psql -U aisp -d aisp_platform < backup.sql
```

## Monitoring

```bash
# Service health
curl http://localhost:4005/health

# Prometheus metrics
curl http://localhost:9090/metrics

# Grafana dashboards
open http://localhost:3333  # admin/admin
```

## Troubleshooting

| Issue | Check |
|-------|-------|
| Services won't start | `docker compose logs <service>` |
| Database connection errors | Verify Postgres is healthy: `docker compose ps postgres` |
| Migration failures | Check migration order, look for constraint violations |
| Auth failures | Verify JWT_SECRET is consistent across services |
| JWT key rotation | Set JWT_PREVIOUS_SECRETS=old_key and restart; tokens signed with old key remain valid during rotation window |
| Stub connection issues | Stubs run on ports 4100-4103, internal network only |
