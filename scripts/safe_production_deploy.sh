#!/usr/bin/env bash
# Trademun guarded production deploy.
# Usage:
#   bash scripts/safe_production_deploy.sh --check <approved-main-sha>
#   TRADEMUN_CI_APPROVED_SHA=<same-sha> bash scripts/safe_production_deploy.sh --apply <approved-main-sha>
# Schema, migration, Compose and Caddy changes are intentionally blocked for manual review.
set -Eeuo pipefail
umask 077

APP_DIR="${TRADEMUN_ROOT:-/opt/trademun}"
EXPECTED_BRANCH="main"
API_CONTAINER="trademun-api"
SCHEDULER_CONTAINER="trademun-scheduler"
DB_USER="${TRADEMUN_DB_USER:-trademun}"
DB_NAME="${TRADEMUN_DB_NAME:-trademun}"
API_HEALTH_URL="http://127.0.0.1:8000/health"
PUBLIC_API_HEALTH_URL="${TRADEMUN_PUBLIC_API_HEALTH_URL:-https://api.trademun.ir/health}"
PUBLIC_WEB_URL="${TRADEMUN_PUBLIC_WEB_URL:-https://trademun.ir/}"
LOCK_FILE="${TRADEMUN_DEPLOY_LOCK:-/run/lock/trademun-safe-production-deploy.lock}"

log() { printf '[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }
die() { log "FATAL: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"; }

usage() {
  cat <<'USAGE'
Usage:
  bash scripts/safe_production_deploy.sh --check <full-40-char-main-sha>
  TRADEMUN_CI_APPROVED_SHA=<same-sha> bash scripts/safe_production_deploy.sh --apply <full-40-char-main-sha>

--check is read-only: no fetch, backup, Git update, build, or restart.
--apply fetches origin/main, validates the exact SHA, creates backups, then deploys.
USAGE
}

[[ $# -eq 2 ]] || { usage; exit 2; }
MODE="$1"
TARGET="$2"
[[ "$MODE" == "--check" || "$MODE" == "--apply" ]] || { usage; exit 2; }
[[ "$TARGET" =~ ^[0-9a-fA-F]{40}$ ]] || die "Target must be a full 40-character commit SHA."
TARGET="$(printf '%s' "$TARGET" | tr 'A-F' 'a-f')"

[[ -d "$APP_DIR/.git" ]] || die "Git repository not found at $APP_DIR"
cd "$APP_DIR" || die "Cannot enter project directory: $APP_DIR"

for cmd in git docker curl tar sha256sum flock date grep find xargs head dirname tr id chmod touch tee sleep mkdir; do need "$cmd"; done
docker compose version >/dev/null 2>&1 || die "Docker Compose is unavailable."

if [[ "$MODE" == "--apply" ]]; then
  [[ "${TRADEMUN_CI_APPROVED_SHA:-}" == "$TARGET" ]] || die "Verify required CI checks are green, then set TRADEMUN_CI_APPROVED_SHA to this exact target SHA."
  [[ "$(id -u)" -eq 0 ]] || die "--apply must run as root."
  mkdir -p "$(dirname "$LOCK_FILE")"
  exec 9>"$LOCK_FILE"
  flock -n 9 || die "Another Trademun deployment holds the lock."
  LOG_FILE="/var/log/trademun-deploy-$(date -u '+%Y%m%d-%H%M%S').log"
  touch "$LOG_FILE"
  chmod 600 "$LOG_FILE"
  exec > >(tee -a "$LOG_FILE") 2>&1
  log "Starting guarded deployment. Target=$TARGET Log=$LOG_FILE"
fi

BRANCH="$(git branch --show-current)"
[[ "$BRANCH" == "$EXPECTED_BRANCH" ]] || die "Expected branch '$EXPECTED_BRANCH'; current branch is '$BRANCH'."
[[ -f .env && ! -L .env ]] || die "Expected a regular, non-symlink .env file."
[[ ! -e data/maintenance.flag ]] || die "Maintenance flag exists. Review maintenance state before deploying."

if ! git diff --quiet || ! git diff --cached --quiet; then
  git status --short
  die "Tracked working-tree changes exist. Preserve and review them before deployment."
fi

# Preserve only known server-side artifacts; never stage or delete them.
while IFS= read -r path; do
  [[ -z "$path" ]] && continue
  case "$path" in
    .env.backup-*)
      [[ -f "$path" && ! -L "$path" ]] || die "Env backup is not a regular file: $path"
      log "Preserving existing env backup: $path" ;;
    data/scheduler_status.json|scripts_backup_signals_log.sh)
      log "Preserving recognized runtime artifact: $path" ;;
    *)
      git status --short
      die "Unrecognized untracked path: $path" ;;
  esac
done < <(git ls-files --others --exclude-standard)

# Validate live services and shared backend image before any mutation.
for service in api scheduler frontend postgres caddy; do
  cid="$(docker compose ps -q "$service" 2>/dev/null | head -n1)"
  [[ -n "$cid" ]] || die "Compose service '$service' has no container."
  state="$(docker inspect --format '{{.State.Status}}' "$cid")"
  [[ "$state" == "running" ]] || die "Service '$service' is not running (state=$state)."
done

API_IMAGE="$(docker inspect --format '{{.Image}}' "$API_CONTAINER")"
SCHED_IMAGE="$(docker inspect --format '{{.Image}}' "$SCHEDULER_CONTAINER")"
[[ "$API_IMAGE" == "$SCHED_IMAGE" ]] || die "Live API and Scheduler Image IDs differ; stop and investigate."

PG_CID="$(docker compose ps -q postgres | head -n1)"
PG_HEALTH="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$PG_CID")"
[[ "$PG_HEALTH" == "healthy" ]] || die "PostgreSQL is not healthy (health=$PG_HEALTH)."
docker compose config --quiet || die "Current Compose configuration is invalid."

if [[ "$MODE" == "--apply" ]]; then
  log "Fetching origin/main; no pull or implicit branch movement will be used."
  git fetch --no-tags origin main || die "git fetch origin main failed."
fi

git cat-file -e "$TARGET^{commit}" 2>/dev/null || die "Target commit is not available locally."
git show-ref --verify --quiet refs/remotes/origin/main || die "origin/main is unavailable; fetch it before --check."
REMOTE_MAIN="$(git rev-parse origin/main)"
[[ "$TARGET" == "$REMOTE_MAIN" ]] || die "Target SHA must exactly equal the current origin/main HEAD."
git merge-base --is-ancestor "$TARGET" origin/main || die "Target SHA is not reachable from origin/main."
CURRENT="$(git rev-parse HEAD)"
git merge-base --is-ancestor "$CURRENT" "$TARGET" || die "Target is not a fast-forward from the current server HEAD."

if [[ "$CURRENT" == "$TARGET" ]]; then
  log "Server is already at target SHA; no deployment is necessary."
  exit 0
fi

CHANGED="$(git diff --name-only "$CURRENT" "$TARGET")"
[[ -n "$CHANGED" ]] || die "Target differs but contains no changed paths; inspect Git history manually."
log "Current SHA: $CURRENT"
log "Approved target SHA: $TARGET"
log "Changed paths:"
printf '%s\n' "$CHANGED"

# These changes need a separately reviewed migration/infrastructure procedure.
if printf '%s\n' "$CHANGED" | grep -Eq '(^|/)(alembic|migrations)/|^alembic\.ini$|^api/(models|database|schema)\.py$|(^|/)[^/]*migration[^/]*\.(py|sql)$|(^|/)docker-compose[^/]*\.ya?ml$|^compose\.ya?ml$|^Caddyfile$'; then
  die "Schema, migration, Compose, or Caddy change detected. Manual review is required."
fi

NEED_BACKEND=false
NEED_FRONTEND=false
NO_CACHE_BACKEND=false
if printf '%s\n' "$CHANGED" | grep -Eq '^(api/|core/|services/)|^(requirements\.txt|Dockerfile)$'; then NEED_BACKEND=true; fi
if printf '%s\n' "$CHANGED" | grep -Eq '^frontend/'; then NEED_FRONTEND=true; fi
if printf '%s\n' "$CHANGED" | grep -Eq '^(requirements\.txt|Dockerfile)$'; then NO_CACHE_BACKEND=true; fi

if [[ "$MODE" == "--check" ]]; then
  log "CHECK PASSED: no deployment changes were made."
  log "Backend build=$NEED_BACKEND Frontend build=$NEED_FRONTEND Backend no-cache=$NO_CACHE_BACKEND"
  exit 0
fi

# Create and validate backups before moving Git or rebuilding any image.
STAMP="$(date -u '+%Y%m%d-%H%M%S')"
BACKUP_DIR="$APP_DIR/backups/$STAMP"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

log "Creating PostgreSQL custom-format backup."
docker compose exec -T postgres pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$BACKUP_DIR/postgres.dump"
[[ -s "$BACKUP_DIR/postgres.dump" ]] || die "PostgreSQL dump is empty."
docker compose exec -T postgres pg_restore --list < "$BACKUP_DIR/postgres.dump" > "$BACKUP_DIR/postgres.dump.list"
[[ -s "$BACKUP_DIR/postgres.dump.list" ]] || die "PostgreSQL dump validation failed."

log "Creating protected runtime/env archive."
tar --ignore-failed-read -czf "$BACKUP_DIR/runtime-env.tar.gz" .env Caddyfile data fonts 2>/dev/null
[[ -s "$BACKUP_DIR/runtime-env.tar.gz" ]] || die "Runtime/env archive is empty."
ARCHIVE_ENTRIES="$BACKUP_DIR/runtime-env-entries.txt"
tar -tzf "$BACKUP_DIR/runtime-env.tar.gz" > "$ARCHIVE_ENTRIES" || die "Runtime/env archive listing failed."
grep -Eq '(^|/)\\.env$' "$ARCHIVE_ENTRIES" || die "Runtime/env archive does not contain .env."

log "Creating and validating Git bundle."
git bundle create "$BACKUP_DIR/repository.bundle" --all
git bundle verify "$BACKUP_DIR/repository.bundle" > "$BACKUP_DIR/repository-bundle.verify.txt" 2>&1

log "Recording signals_log baseline."
SIGNALS_SQL="SELECT COUNT(*) || '|' || COALESCE(MIN(id)::text,'') || '|' || COALESCE(MAX(id)::text,'') || '|' || MD5(COALESCE(STRING_AGG(id::text, ',' ORDER BY id),'')) FROM signals_log;"
docker compose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -Atc "$SIGNALS_SQL" > "$BACKUP_DIR/signals-log-before-deploy.txt"
grep -Eq '^[0-9]+[|]' "$BACKUP_DIR/signals-log-before-deploy.txt" || die "signals_log baseline could not be validated."

find "$BACKUP_DIR" -maxdepth 1 -type f ! -name SHA256SUMS -print0 | xargs -0 -r sha256sum > "$BACKUP_DIR/SHA256SUMS"
[[ -s "$BACKUP_DIR/SHA256SUMS" ]] || die "Backup checksum manifest is empty."
sha256sum -c "$BACKUP_DIR/SHA256SUMS" || die "Backup checksum verification failed."
chmod -R go-rwx "$BACKUP_DIR"
log "Backup completed and checksummed: $BACKUP_DIR"

log "Fast-forwarding local main to the exact approved SHA."
git merge --ff-only "$TARGET"
[[ "$(git rev-parse HEAD)" == "$TARGET" ]] || die "Server HEAD does not equal the approved target after fast-forward."
docker compose config --quiet || die "Compose configuration failed after fast-forward."

if [[ "$NEED_BACKEND" == true ]]; then
  if [[ "$NO_CACHE_BACKEND" == true ]]; then
    log "Building shared backend image without cache."
    docker compose build --no-cache api
  else
    log "Building shared backend image."
    docker compose build api
  fi
  log "Updating API and Scheduler together from the same shared image."
  docker compose up -d --no-deps api scheduler
fi

if [[ "$NEED_FRONTEND" == true ]]; then
  log "Building and updating Frontend."
  docker compose up -d --build --no-deps frontend
fi

log "Waiting for local API health endpoint."
HEALTHY=false
for ((attempt=1; attempt<=45; attempt++)); do
  if curl --fail --silent --show-error --max-time 5 "$API_HEALTH_URL" >/dev/null 2>&1; then
    HEALTHY=true
    break
  fi
  sleep 2
done
[[ "$HEALTHY" == true ]] || {
  docker compose ps
  docker compose logs api --tail 100 || true
  die "API health check did not pass within 90 seconds. No automatic rollback was attempted."
}

API_IMAGE="$(docker inspect --format '{{.Image}}' "$API_CONTAINER")"
SCHED_IMAGE="$(docker inspect --format '{{.Image}}' "$SCHEDULER_CONTAINER")"
[[ "$API_IMAGE" == "$SCHED_IMAGE" ]] || die "Post-deploy API/Scheduler Image IDs differ."

for service in api scheduler frontend postgres caddy; do
  cid="$(docker compose ps -q "$service" 2>/dev/null | head -n1)"
  [[ -n "$cid" ]] || die "Post-deploy service '$service' has no container."
  state="$(docker inspect --format '{{.State.Status}}' "$cid")"
  [[ "$state" == "running" ]] || die "Post-deploy service '$service' is not running."
done

curl --fail --silent --show-error --max-time 20 "$PUBLIC_API_HEALTH_URL" >/dev/null || die "Public API health endpoint failed."
curl --fail --silent --show-error --max-time 20 "$PUBLIC_WEB_URL" >/dev/null || die "Public website endpoint failed."
curl --fail --silent --show-error --max-time 15 http://127.0.0.1:3000/ >/dev/null || die "Local Frontend endpoint failed."
docker exec "$(docker compose ps -q caddy)" caddy validate --config /etc/caddy/Caddyfile >/dev/null || die "Caddy configuration validation failed."

log "Running read-only deployment audit."
AUDIT_FILE="$BACKUP_DIR/deploy-audit.txt"
if ! TRADEMUN_EXPECTED_COMMIT="$TARGET" \
     TRADEMUN_SIGNALS_BASELINE="$BACKUP_DIR/signals-log-before-deploy.txt" \
     TRADEMUN_ROOT="$APP_DIR" \
     TRADEMUN_DB_USER="$DB_USER" \
     TRADEMUN_DB_NAME="$DB_NAME" \
     bash scripts/deploy_audit.sh | tee "$AUDIT_FILE"; then
  die "Deployment audit returned a failure. Review $AUDIT_FILE"
fi
if grep -Eq 'FAIL: [1-9][0-9]*([[:space:]]|$)' "$AUDIT_FILE"; then
  die "Deployment audit reported FAIL items. Review $AUDIT_FILE"
fi

log "DEPLOYMENT COMPLETED."
log "Commit: $TARGET"
log "Backup: $BACKUP_DIR"
log "Audit: $AUDIT_FILE"
log "API/Scheduler image: $API_IMAGE"
log "Manual desktop/mobile UI smoke tests are still required."
log "No automatic rollback, image cleanup, volume cleanup, or live trading action was performed." "$ARCHIVE_ENTRIES" || die "Runtime/env archive does not contain .env."

log "Creating and validating Git bundle."
git bundle create "$BACKUP_DIR/repository.bundle" --all
git bundle verify "$BACKUP_DIR/repository.bundle" > "$BACKUP_DIR/repository-bundle.verify.txt" 2>&1

log "Recording signals_log baseline."
SIGNALS_SQL="SELECT COUNT(*) || '|' || COALESCE(MIN(id)::text,'') || '|' || COALESCE(MAX(id)::text,'') || '|' || MD5(COALESCE(STRING_AGG(id::text, ',' ORDER BY id),'')) FROM signals_log;"
docker compose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -Atc "$SIGNALS_SQL" > "$BACKUP_DIR/signals-log-before-deploy.txt"
grep -Eq '^[0-9]+[|]' "$BACKUP_DIR/signals-log-before-deploy.txt" || die "signals_log baseline could not be validated."

find "$BACKUP_DIR" -maxdepth 1 -type f ! -name SHA256SUMS -print0 | xargs -0 -r sha256sum > "$BACKUP_DIR/SHA256SUMS"
[[ -s "$BACKUP_DIR/SHA256SUMS" ]] || die "Backup checksum manifest is empty."
sha256sum -c "$BACKUP_DIR/SHA256SUMS" || die "Backup checksum verification failed."
chmod -R go-rwx "$BACKUP_DIR"
log "Backup completed and checksummed: $BACKUP_DIR"

log "Fast-forwarding local main to the exact approved SHA."
git merge --ff-only "$TARGET"
[[ "$(git rev-parse HEAD)" == "$TARGET" ]] || die "Server HEAD does not equal the approved target after fast-forward."
docker compose config --quiet || die "Compose configuration failed after fast-forward."

if [[ "$NEED_BACKEND" == true ]]; then
  if [[ "$NO_CACHE_BACKEND" == true ]]; then
    log "Building shared backend image without cache."
    docker compose build --no-cache api
  else
    log "Building shared backend image."
    docker compose build api
  fi
  log "Updating API and Scheduler together from the same shared image."
  docker compose up -d --no-deps api scheduler
fi

if [[ "$NEED_FRONTEND" == true ]]; then
  log "Building and updating Frontend."
  docker compose up -d --build --no-deps frontend
fi

log "Waiting for local API health endpoint."
HEALTHY=false
for ((attempt=1; attempt<=45; attempt++)); do
  if curl --fail --silent --show-error --max-time 5 "$API_HEALTH_URL" >/dev/null 2>&1; then
    HEALTHY=true
    break
  fi
  sleep 2
done
[[ "$HEALTHY" == true ]] || {
  docker compose ps
  docker compose logs api --tail 100 || true
  die "API health check did not pass within 90 seconds. No automatic rollback was attempted."
}

API_IMAGE="$(docker inspect --format '{{.Image}}' "$API_CONTAINER")"
SCHED_IMAGE="$(docker inspect --format '{{.Image}}' "$SCHEDULER_CONTAINER")"
[[ "$API_IMAGE" == "$SCHED_IMAGE" ]] || die "Post-deploy API/Scheduler Image IDs differ."

for service in api scheduler frontend postgres caddy; do
  cid="$(docker compose ps -q "$service" 2>/dev/null | head -n1)"
  [[ -n "$cid" ]] || die "Post-deploy service '$service' has no container."
  state="$(docker inspect --format '{{.State.Status}}' "$cid")"
  [[ "$state" == "running" ]] || die "Post-deploy service '$service' is not running."
done

curl --fail --silent --show-error --max-time 20 "$PUBLIC_API_HEALTH_URL" >/dev/null || die "Public API health endpoint failed."
curl --fail --silent --show-error --max-time 20 "$PUBLIC_WEB_URL" >/dev/null || die "Public website endpoint failed."
curl --fail --silent --show-error --max-time 15 http://127.0.0.1:3000/ >/dev/null || die "Local Frontend endpoint failed."
docker exec "$(docker compose ps -q caddy)" caddy validate --config /etc/caddy/Caddyfile >/dev/null || die "Caddy configuration validation failed."

log "Running read-only deployment audit."
AUDIT_FILE="$BACKUP_DIR/deploy-audit.txt"
if ! TRADEMUN_EXPECTED_COMMIT="$TARGET" \
     TRADEMUN_SIGNALS_BASELINE="$BACKUP_DIR/signals-log-before-deploy.txt" \
     TRADEMUN_ROOT="$APP_DIR" \
     TRADEMUN_DB_USER="$DB_USER" \
     TRADEMUN_DB_NAME="$DB_NAME" \
     bash scripts/deploy_audit.sh | tee "$AUDIT_FILE"; then
  die "Deployment audit returned a failure. Review $AUDIT_FILE"
fi
if grep -Eq 'FAIL: [1-9][0-9]*([[:space:]]|$)' "$AUDIT_FILE"; then
  die "Deployment audit reported FAIL items. Review $AUDIT_FILE"
fi

log "DEPLOYMENT COMPLETED."
log "Commit: $TARGET"
log "Backup: $BACKUP_DIR"
log "Audit: $AUDIT_FILE"
log "API/Scheduler image: $API_IMAGE"
log "Manual desktop/mobile UI smoke tests are still required."
log "No automatic rollback, image cleanup, volume cleanup, or live trading action was performed."