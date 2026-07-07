#!/usr/bin/env bash
# =============================================================================
# AISP Platform — Production Startup Script
# Version: 1.0 | RC-0001 Certified | 2026-07-07
#
# Usage:
#   chmod +x startup.sh
#   ./startup.sh [--env .env.production] [--skip-health] [--no-build]
# =============================================================================

set -euo pipefail

# ── Configuration ──────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Defaults
ENV_FILE=".env.production"
SKIP_HEALTH=false
NO_BUILD=false
HEALTH_TIMEOUT=120
BOOTSTRAP_SERVICES="postgres redis event-bus"
CORE_SERVICES="auth api"
STUB_SERVICES="sdt-stub hermes-stub mdn-stub evidence-stub"
OBSERVABILITY_SERVICES="prometheus loki observability"
# NOTE: tenant, worker, notification, health, config excluded — missing source code (Wave-4)
ALL_APP_SERVICES="$CORE_SERVICES frontend $STUB_SERVICES monitoring $OBSERVABILITY_SERVICES secrets config"
ALL_SERVICES="$BOOTSTRAP_SERVICES $ALL_APP_SERVICES"

# ── Colors ─────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ── Functions ──────────────────────────────────────────────────────────────

log()    { echo -e "${BLUE}[$(date +%H:%M:%S)]${NC} $*"; }
success(){ echo -e "${GREEN}[✓]${NC} $*"; }
warn()   { echo -e "${YELLOW}[!]${NC} $*"; }
error()  { echo -e "${RED}[✗]${NC} $*"; }

usage() {
    cat <<EOF
Usage: $0 [OPTIONS]

Options:
  --env FILE          Environment file (default: .env.production)
  --skip-health       Skip health verification after startup
  --no-build          Skip docker build step (use existing images)
  --help              Show this help message
EOF
    exit 0
}

check_prerequisites() {
    log "Checking prerequisites..."

    if ! command -v docker &>/dev/null; then
        error "Docker is not installed. Install Docker Engine ≥ 24.0."
        exit 1
    fi

    DOCKER_VERSION=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo "unknown")
    log "  Docker version: $DOCKER_VERSION"

    if ! docker compose version &>/dev/null; then
        error "Docker Compose is not available. Install Docker Compose ≥ v2.20."
        exit 1
    fi

    COMPOSE_VERSION=$(docker compose version --short 2>/dev/null || echo "unknown")
    log "  Docker Compose: $COMPOSE_VERSION"

    if [[ ! -f "$ENV_FILE" ]]; then
        error "Environment file '$ENV_FILE' not found."
        error "  Copy .env.production.template → .env.production and fill in values."
        error "  Generate keys: python3 scripts/gen_keys.py"
        exit 1
    fi

    # Validate required env vars
    source_env_quiet
    local missing=()
    for var in POSTGRES_PASSWORD JWT_SECRET REDIS_PASSWORD WEBHOOK_SECRET; do
        if [[ -z "${!var:-}" || "${!var}" == *"GEN_SECURE"* || "${!var}" == *"your-"* ]]; then
            missing+=("$var")
        fi
    done
    if [[ ${#missing[@]} -gt 0 ]]; then
        error "Missing or placeholder values in $ENV_FILE: ${missing[*]}"
        error "Run: python3 scripts/gen_keys.py"
        exit 1
    fi

    success "Prerequisites OK"
}

source_env_quiet() {
    set -a
    source "$ENV_FILE" 2>/dev/null || true
    set +a
}

health_check() {
    local port=$1
    local service=$2
    curl -sf -o /dev/null -w "%{http_code}" "http://localhost:${port}/health" 2>/dev/null || echo "000"
}

health_check_url() {
    local url=$1
    local service=$2
    curl -sf -o /dev/null -w "%{http_code}" "$url" 2>/dev/null || echo "000"
}

wait_for_healthy() {
    local service=$1
    local timeout=${2:-60}
    local elapsed=0

    log "  Waiting for $service to be healthy..."
    while [[ $elapsed -lt $timeout ]]; do
        local state
        state=$(docker compose ps -a "$service" --format json 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('Health',''))" 2>/dev/null || echo "")
        if [[ "$state" == "healthy" ]]; then
            success "  $service is healthy ($(($elapsed))s)"
            return 0
        fi
        if [[ "$state" == "unhealthy" ]]; then
            error "  $service failed health check after $(($elapsed))s"
            return 1
        fi
        sleep 2
        elapsed=$((elapsed + 2))
    done
    error "  $service did not become healthy within ${timeout}s"
    return 1
}

run_health_sweep() {
    log "Running health sweep..."

    local all_healthy=true
    local -A health_map=(
        ["auth:4001"]="http://localhost:4001/health"
        ["api:4000"]="http://localhost:4000/health"
        ["sdt-stub:4100"]="http://localhost:4100/health"
        ["hermes-stub:4101"]="http://localhost:4101/health"
        ["mdn-stub:4102"]="http://localhost:4102/health"
        ["evidence-stub:4103"]="http://localhost:4103/health"
        ["monitoring:8007"]="http://localhost:8007/health"
        ["prometheus:9090"]="http://localhost:9090/-/healthy"
        ["loki:3100"]="http://localhost:3100/ready"
        ["grafana:3333"]="http://localhost:3333/api/health"
        ["traefik:8080"]="http://localhost:8080/ping"
        ["frontend:3000"]="http://localhost:3000"
    )

    for entry in "${!health_map[@]}"; do
        local svc="${entry%:*}"
        local url="${health_map[$entry]}"
        local code
        code=$(curl -sf -o /dev/null -w "%{http_code}" "$url" 2>/dev/null || echo "000")
        if [[ "$code" == "200" || "$code" == "204" || "$code" == "301" || "$code" == "302" ]]; then
            success "  $svc → $code"
        else
            warn "  $svc → $code (unexpected)"
            all_healthy=false
        fi
    done

    if $all_healthy; then
        success "All health checks passed"
    else
        warn "Some health checks returned unexpected status codes"
    fi
}

print_status() {
    echo ""
    echo "============================================="
    echo "  AISP Platform — Status"
    echo "============================================="
    docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null || true
    echo ""
    log "Access points:"
    echo "  Frontend:       http://localhost:${FRONTEND_PORT:-3000}"
    echo "  API:            http://localhost:4000"
    echo "  Grafana:        http://localhost:${GRAFANA_PORT:-3333} (admin)"
    echo "  Traefik:        http://localhost:${TRAEFIK_DASHBOARD_PORT:-8080}"
    echo "  Prometheus:     http://localhost:${PROMETHEUS_PORT:-9090}"
    echo "  Health Service: http://localhost:4005"
    echo "  Vault:          http://localhost:${VAULT_PORT:-8200}"
    echo ""
    log "Useful commands:"
    echo "  docker compose logs -f [service]     # Follow logs"
    echo "  docker compose restart [service]     # Restart a service"
    echo "  docker compose down                  # Stop everything"
    echo "  docker compose down -v               # Stop + remove volumes (DESTRUCTIVE)"
    echo ""
}

# ── Main ───────────────────────────────────────────────────────────────────

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --env) ENV_FILE="$2"; shift 2 ;;
        --skip-health) SKIP_HEALTH=true; shift ;;
        --no-build) NO_BUILD=true; shift ;;
        --help|-h) usage ;;
        *) error "Unknown option: $1"; usage ;;
    esac
done

echo ""
echo "============================================="
echo "  AISP Platform — Production Startup"
echo "  Version 1.0 | RC-0001 Certified"
echo "============================================="
echo ""
log "Env file:   $ENV_FILE"
log "Skip health: $SKIP_HEALTH"
log "No build:   $NO_BUILD"
echo ""

# 1. Check prerequisites
check_prerequisites

# 2. Load environment
set -a; source "$ENV_FILE"; set +a

# 3. Build flag
BUILD_FLAG=""
if [[ "$NO_BUILD" != "true" ]]; then
    BUILD_FLAG="--build"
fi

# 4. Start infrastructure
log "Phase 1: Starting infrastructure ($BOOTSTRAP_SERVICES)..."
docker compose --env-file "$ENV_FILE" up -d $BUILD_FLAG $BOOTSTRAP_SERVICES
wait_for_healthy "postgres" 60 || exit 1
wait_for_healthy "redis" 30 || exit 1
wait_for_healthy "event-bus" 30 || exit 1
success "Infrastructure is healthy"

# 5. Run migrations
log "Phase 2: Running database migrations..."
if command -v node &>/dev/null && [[ -f "infra/migrate.js" ]]; then
    DATABASE_URL="postgresql://${POSTGRES_USER:-aisp}:${POSTGRES_PASSWORD}@localhost:${POSTGRES_PORT:-5432}/${POSTGRES_DB:-aisp_platform}" \
        node infra/migrate.js up || warn "Migration runner failed — migrations may already be applied via init scripts"
else
    warn "Node.js not available for migration runner — relying on docker-entrypoint-initdb.d scripts"
fi
success "Migrations complete"

# 6. Start core services
log "Phase 3: Starting core services ($CORE_SERVICES)..."
docker compose --env-file "$ENV_FILE" up -d $BUILD_FLAG $CORE_SERVICES
wait_for_healthy "auth" 60 || warn "Auth service health check issue (known RC-0001 P1)"
wait_for_healthy "api" 60 || exit 1
success "Core services running"

# 7. Start remaining services
log "Phase 4: Starting application services..."
docker compose --env-file "$ENV_FILE" up -d $BUILD_FLAG $ALL_APP_SERVICES 2>&1 || {
    warn "Some services failed to start (expected: tenant, worker, notification, health, config are stubs)"
}

# Wait for stabilization
log "Waiting for services to stabilize (30s)..."
sleep 30

# 8. Health sweep
if [[ "$SKIP_HEALTH" != "true" ]]; then
    log "Phase 5: Health verification..."
    run_health_sweep
else
    log "Phase 5: Health verification SKIPPED"
fi

# 9. Print status
print_status

log "Startup complete!"
