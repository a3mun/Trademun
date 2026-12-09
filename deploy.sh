#!/usr/bin/env bash
set -Eeuo pipefail

# Trademun production deployment helper.
# Run from the checked-out repository on the deployment host.

APP_DIR="/opt/trademun"
API_CONTAINER="trademun-api"
SCHEDULER_CONTAINER="trademun-scheduler"
HEALTH_URL="http://127.0.0.1:8000/health"

cd "$APP_DIR"

log() { printf '\n[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }
die() { log "ERROR: $*"; exit 1; }

command -v git >/dev/null 2>&1 || die "git is not installed."
command -v docker >/dev/null 2>&1 || die "docker is not installed."
docker compose version >/dev/null 2>&1 || die "Docker Compose is unavailable."

BRANCH="$(git branch --show-current)"
[ -n "$BRANCH" ] || die "Detached HEAD detected. Check out the approved deployment branch first."
UPSTREAM="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)" || die "No upstream is configured for branch '$BRANCH'."

log "Deployment branch: $BRANCH"
log "Upstream: $UPSTREAM"

if [ -n "$(git status --porcelain)" ]; then
    git status --short
    die "Working tree is not clean. Preserve and review server-side changes before pulling."
fi

BEFORE="$(git rev-parse HEAD)"
log "Fetching and fast-forwarding from $UPSTREAM"
git fetch --prune
git pull --ff-only
AFTER="$(git rev-parse HEAD)"

if [ "$BEFORE" = "$AFTER" ]; then
    log "No new commits. Nothing to deploy."
    exit 0
fi

CHANGED="$(git diff --name-only "$BEFORE" "$AFTER")"
log "Changed paths:"
printf '%s\n' "$CHANGED"

# Schema and migration changes require a reviewed backup/migration plan.
if printf '%s\n' "$CHANGED" | grep -qE '^(api/models\.py|api/database\.py|alembic/|migrations/)'; then
    die "Database model/migration files changed. Stop for explicit schema review and verified backup; no automatic migration is run."
fi

# Compose topology changes can affect persistent services and must be reviewed manually.
if printf '%s\n' "$CHANGED" | grep -qE '^docker-compose\.yml$'; then
    die "docker-compose.yml changed. Review the service/volume/port diff and deployment plan manually before continuing."
fi

NEED_BACKEND=false
NEED_FRONTEND=false
NEED_CADDY=false
NO_CACHE_BACKEND=false

if printf '%s\n' "$CHANGED" | grep -qE '^(api/|core/|services/|requirements\.txt|Dockerfile)$|^(api/|core/|services/)|^(requirements\.txt|Dockerfile)$'; then
    NEED_BACKEND=true
fi

if printf '%s\n' "$CHANGED" | grep -qE '^frontend/'; then
    NEED_FRONTEND=true
fi

if printf '%s\n' "$CHANGED" | grep -qE '^Caddyfile$'; then
    NEED_CADDY=true
fi

if printf '%s\n' "$CHANGED" | grep -qE '^(requirements\.txt|Dockerfile)$'; then
    NO_CACHE_BACKEND=true
fi

docker compose config --quiet || die "docker compose config validation failed."

if [ "$NEED_BACKEND" = true ]; then
    if [ "$NO_CACHE_BACKEND" = true ]; then
        log "Building shared backend image without cache (Dockerfile/requirements changed)."
        docker compose build --no-cache api
    else
        log "Building shared backend image."
        docker compose build api
    fi

    log "Updating API and Scheduler together from the same image."
    docker compose up -d api scheduler

    API_IMAGE="$(docker inspect "$API_CONTAINER" --format '{{.Image}}')"
    SCHEDULER_IMAGE="$(docker inspect "$SCHEDULER_CONTAINER" --format '{{.Image}}')"

    if [ "$API_IMAGE" != "$SCHEDULER_IMAGE" ]; then
        log "Image mismatch detected; recreating Scheduler from the newly built shared image."
        docker compose up -d --force-recreate --no-deps scheduler
        API_IMAGE="$(docker inspect "$API_CONTAINER" --format '{{.Image}}')"
        SCHEDULER_IMAGE="$(docker inspect "$SCHEDULER_CONTAINER" --format '{{.Image}}')"
        [ "$API_IMAGE" = "$SCHEDULER_IMAGE" ] || die "API and Scheduler image IDs still differ."
    fi

    log "API and Scheduler image IDs match: $API_IMAGE"

    HEALTHY=false
    for attempt in $(seq 1 30); do
        if curl --fail --silent --show-error "$HEALTH_URL" >/tmp/trademun-deploy-health.txt 2>/dev/null; then
            HEALTHY=true
            break
        fi
        sleep 2
    done
    [ "$HEALTHY" = true ] || {
        docker compose ps
        docker compose logs api --tail 80
        die "API health check did not pass within 60 seconds."
    }
    log "API health check passed."
fi

if [ "$NEED_FRONTEND" = true ]; then
    log "Building and updating Frontend."
    docker compose up -d --build frontend
fi

if [ "$NEED_CADDY" = true ]; then
    log "Caddyfile changed; validating and restarting Caddy."
    docker compose exec -T caddy caddy validate --config /etc/caddy/Caddyfile
    docker compose restart caddy
fi

log "Final service status:"
docker compose ps

log "Deployment script finished. Review service logs and run browser-based smoke tests before considering release complete."
