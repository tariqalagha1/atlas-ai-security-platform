.PHONY: up down restart logs ps migrate seed clean help

# =============================================================================
# AISP Platform — Makefile
# =============================================================================

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

up: ## Start all 18 services
	docker compose up -d

down: ## Stop all services
	docker compose down

restart: ## Restart all services
	docker compose down && docker compose up -d

logs: ## Tail all logs
	docker compose logs -f

logs-%: ## Tail logs for a specific service (e.g., make logs-api)
	docker compose logs -f $*

ps: ## Show service status
	docker compose ps

migrate: ## Run database migrations
	docker compose exec api node infra/migrate.js up

migrate-down: ## Rollback all migrations
	docker compose exec api node infra/migrate.js down

migrate-status: ## Show migration status
	docker compose exec api node infra/migrate.js status

seed: ## Run seed data
	docker compose exec -T postgres psql -U aisp -d aisp_platform < infra/seeds/001_seed_data.sql

db-reset: ## Drop and recreate database
	docker compose down -v postgres
	docker compose up -d postgres
	@sleep 5
	docker compose exec api node infra/migrate.js up
	$(MAKE) seed

clean: ## Remove all containers, volumes, and images
	docker compose down -v --rmi all

db-shell: ## Open database shell
	docker compose exec postgres psql -U aisp -d aisp_platform

redis-shell: ## Open Redis shell
	docker compose exec redis redis-cli -a $(REDIS_PASSWORD)

nats-shell: ## Open NATS shell
	docker compose exec event-bus nats server check connection -s nats://localhost:4222

health: ## Check all service health
	@for port in 4000 4001 4002 4003 4004 4005 4006 4100 4101 4102 4103; do \
		echo -n "Port $$port: "; \
		curl -s -o /dev/null -w "%{http_code}" http://localhost:$$port/health 2>/dev/null || echo "DOWN"; \
	done
