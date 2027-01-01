#!/usr/bin/env bash
set -euo pipefail

# Controlled pinned-SHA deploy script strictly for branch:
# fix/paper-quote-exit-local-worker
# Never prints .env values or secrets. Never runs `docker compose down --rmi all`.

readonly TARGET_BRANCH="fix/paper-quote-exit-local-worker"
TARGET_SHA="${1:-}"
CI_VERIFIED=false

shift || true
for arg in "$@"; do
  case "$arg" in
    --ci-verified)
      CI_VERIFIED=true
      ;;
    *)
      echo "ERROR: Unknown argument: $arg" >&2
      echo "Usage: $0 <40-char-commit-sha> [--ci-verified]" >&2
      exit 1
      ;;
  esac
done

if [[ ! "$TARGET_SHA" =~ ^[0-9a-f]{40}$ ]]; then
  echo "ERROR: Explicit pinned 40-character lowercase hex commit SHA is required." >&2
  echo "Usage: $0 <40-char-commit-sha> [--ci-verified]" >&2
  exit 1
fi

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
if [[ "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]]; then
  echo "ERROR: Refusing deploy on branch '$CURRENT_BRANCH'." >&2
  echo "This script is strictly locked to '$TARGET_BRANCH' (never main or other branches)." >&2
  exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
  echo "ERROR: Working tree is not clean. Commit or stash changes before deploying." >&2
  exit 1
fi

echo "==> Fetching origin/$TARGET_BRANCH..."
git fetch origin "$TARGET_BRANCH"

if ! git cat-file -e "${TARGET_SHA}^{commit}" 2>/dev/null; then
  echo "ERROR: Target commit $TARGET_SHA not found after fetch." >&2
  exit 1
fi

if ! git merge-base --is-ancestor HEAD "$TARGET_SHA"; then
  echo "ERROR: Target commit $TARGET_SHA is not a fast-forward descendant of HEAD ($(git rev-parse HEAD))." >&2
  exit 1
fi

if command -v gh >/dev/null 2>&1; then
  echo "==> Checking GitHub Actions CI status for $TARGET_SHA via gh..."
  CI_CONCLUSION="$(gh run list --commit "$TARGET_SHA" --limit 20 --json status,conclusion --jq '[.[] | select(.status == "completed")] | if length == 0 then "pending" elif any(.conclusion != "success" and .conclusion != "skipped" and .conclusion != "neutral") then "failed" else "success" end' 2>/dev/null || echo "unknown")"
  if [[ "$CI_CONCLUSION" != "success" ]]; then
    echo "ERROR: GitHub Actions CI check for $TARGET_SHA did not pass (state: $CI_CONCLUSION)." >&2
    exit 1
  fi
  echo "==> CI checks passed for $TARGET_SHA."
else
  if [[ "$CI_VERIFIED" != "true" ]]; then
    echo "ERROR: 'gh' CLI is not available. Re-run with --ci-verified only after confirming CI passed for $TARGET_SHA." >&2
    exit 1
  fi
  echo "==> gh CLI absent; proceeding with explicit --ci-verified confirmation."
fi

PREV_SHA="$(git rev-parse HEAD)"
UTC_TS="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="./backups/branch-deploy-${UTC_TS}"
mkdir -p "$BACKUP_DIR"
printf '%s\n' "$PREV_SHA" > "${BACKUP_DIR}/prev_sha.txt"
echo "==> Saved previous SHA ($PREV_SHA) to ${BACKUP_DIR}/prev_sha.txt"

if docker compose ps --status running --services 2>/dev/null | grep -qx "postgres"; then
  echo "==> Running PostgreSQL backup via pg_dump (no secrets printed)..."
  docker compose exec -T postgres sh -c 'pg_dump -U "${POSTGRES_USER:-postgres}" "${POSTGRES_DB:-postgres}"' > "${BACKUP_DIR}/db_backup.sql"
  echo "==> Database backup written to ${BACKUP_DIR}/db_backup.sql"
else
  echo "==> PostgreSQL service not running; skipping pg_dump."
fi

print_rollback_instructions() {
  echo "" >&2
  echo "============================================================" >&2
  echo "DEPLOY FAILED — ROLLBACK INSTRUCTIONS" >&2
  echo "Previous SHA: $PREV_SHA" >&2
  echo "Backup dir:   $BACKUP_DIR" >&2
  echo "To rollback:" >&2
  echo "  git checkout $PREV_SHA" >&2
  echo "  # Or fast-forward to a verified revert commit on $TARGET_BRANCH:" >&2
  echo "  # git merge --ff-only <verified-rollback-sha>" >&2
  echo "  docker compose build api scheduler frontend" >&2
  echo "  docker compose up -d --no-deps api scheduler frontend" >&2
  echo "============================================================" >&2
}

trap 'print_rollback_instructions' ERR

echo "==> Fast-forwarding $TARGET_BRANCH to $TARGET_SHA..."
git merge --ff-only "$TARGET_SHA"

echo "==> Rebuilding and restarting api, scheduler, and frontend (preserving build cache)..."
docker compose build api scheduler frontend
docker compose up -d --no-deps api scheduler frontend

echo "==> Running container and endpoint health checks..."
REQUIRED_SERVICES=(api scheduler frontend postgres caddy)
for svc in "${REQUIRED_SERVICES[@]}"; do
  if ! docker compose ps --status running --services | grep -qx "$svc"; then
    echo "ERROR: Service '$svc' is not running after deploy." >&2
    exit 1
  fi
  echo "    [OK] container running: $svc"
done

check_endpoint() {
  local label="$1"
  local url="$2"
  local attempts=12
  local delay=5
  for ((i=1; i<=attempts; i++)); do
    if curl -fsS --max-time 5 "$url" >/dev/null 2>&1; then
      echo "    [OK] endpoint healthy: $label"
      return 0
    fi
    sleep "$delay"
  done
  echo "ERROR: Endpoint health check failed for $label." >&2
  return 1
}

check_endpoint "API" "${API_HEALTH_URL:-localhost:8000/health}"
check_endpoint "Frontend" "${FRONTEND_HEALTH_URL:-localhost:3000}"
check_endpoint "Caddy" "${CADDY_HEALTH_URL:-localhost:80}"

trap - ERR
echo ""
echo "==> Deploy succeeded: $TARGET_BRANCH @ $TARGET_SHA"
echo "==> Previous SHA recorded at: ${BACKUP_DIR}/prev_sha.txt"
