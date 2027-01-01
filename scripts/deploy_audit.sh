#!/usr/bin/env bash
# Trademun deployment audit v6 — READ ONLY
# No deploy, restart, migration, cleanup, or file modification.
set -uo pipefail

ROOT="${TRADEMUN_ROOT:-/opt/trademun}"
EXPECTED_COMMIT="${TRADEMUN_EXPECTED_COMMIT:-}"
API_URL="${TRADEMUN_API_URL:-https://api.trademun.ir/health}"
WEB_URL="${TRADEMUN_WEB_URL:-https://trademun.ir/}"
BASELINE_FILE="${TRADEMUN_SIGNALS_BASELINE:-}"
DB_USER="${TRADEMUN_DB_USER:-trademun}"
DB_NAME="${TRADEMUN_DB_NAME:-trademun}"

PASS=0; WARN=0; FAIL=0; INFO=0
pass(){ printf '  [PASS] %s\n' "$*"; PASS=$((PASS+1)); }
warn(){ printf '  [WARN] %s\n' "$*"; WARN=$((WARN+1)); }
fail(){ printf '  [FAIL] %s\n' "$*"; FAIL=$((FAIL+1)); }
info(){ printf '  [INFO] %s\n' "$*"; INFO=$((INFO+1)); }
section(){ printf '\n===== %s =====\n' "$*"; }

if [[ ! -d "$ROOT" ]]; then printf '[FATAL] Project directory not found: %s\n' "$ROOT" >&2; exit 2; fi
cd "$ROOT" || exit 2

printf 'TRADEMUN DEPLOYMENT AUDIT v6\n'
printf 'Time: %s\nHost: %s\nProject: %s\n' "$(date -Is 2>/dev/null || date)" "$(hostname)" "$ROOT"
printf 'Mode: READ-ONLY (no deploy/restart/migration/write actions)\n'

section "TOOLS AND PROJECT"
for c in docker git curl; do
  if command -v "$c" >/dev/null 2>&1; then pass "$c available"; else fail "$c not installed"; fi
done
if docker compose version >/dev/null 2>&1; then pass "Docker Compose available"; else fail "Docker Compose unavailable"; fi
if [[ -f compose.yaml || -f compose.yml || -f docker-compose.yml ]]; then pass "Compose file found"; else fail "Compose file not found"; fi

section "GIT STATE"
BRANCH="$(git branch --show-current 2>/dev/null || true)"
HEAD="$(git rev-parse HEAD 2>/dev/null || true)"

if [[ -n "$HEAD" ]]; then
  info "Commit: $HEAD"
else
  fail "Cannot determine Git HEAD"
fi

if [[ -n "$EXPECTED_COMMIT" ]]; then
  if [[ "$HEAD" == "$EXPECTED_COMMIT" ]]; then
    pass "HEAD matches expected commit"
  else
    fail "HEAD differs from TRADEMUN_EXPECTED_COMMIT"
  fi
else
  info "Expected commit not supplied; verify displayed SHA against approved release"
fi

if [[ -n "$BRANCH" ]]; then
  info "Branch: $BRANCH"
  case "$BRANCH" in
    deploy/*|feature/*|release/*|main|master)
      pass "Branch name is a recognized deployment/source pattern"
      ;;
    *)
      warn "Unusual branch name; verify target."
      ;;
  esac
elif [[ -n "$EXPECTED_COMMIT" && "$HEAD" == "$EXPECTED_COMMIT" ]]; then
  info "Detached HEAD accepted: exact expected commit verified"
else
  fail "Cannot determine Git branch and no matching expected commit was verified"
fi

if git diff --quiet && git diff --cached --quiet; then
  pass "No tracked-file modifications"
else
  fail "Tracked files have local modifications"
fi

UNTRACKED="$(git ls-files --others --exclude-standard 2>/dev/null || true)"
if [[ -z "$UNTRACKED" ]]; then
  pass "No untracked files"
else
  unexpected=0
  while IFS= read -r f; do
    [[ -z "$f" ]] && continue
    case "$f" in
      data/scheduler_status.json|scripts_backup_signals_log.sh|scripts/deploy_audit.sh)
        info "Known runtime/audit file preserved: $f" ;;
      *)
        warn "Untracked file needs review: $f"; unexpected=1 ;;
    esac
  done <<< "$UNTRACKED"
  (( unexpected == 0 )) && pass "No unexpected untracked files"
fi

section "COMPOSE CONFIGURATION"
if docker compose config --quiet >/dev/null 2>&1; then pass "docker compose config validates"; else fail "docker compose config validation failed (details suppressed)"; fi

section "CONTAINER STATUS"
for svc in api scheduler frontend postgres caddy; do
  cid="$(docker compose ps -q "$svc" 2>/dev/null | head -n1)"
  if [[ -z "$cid" ]]; then fail "Service '$svc' has no container"; continue; fi
  name="$(docker inspect --format '{{.Name}}' "$cid" 2>/dev/null | sed 's#^/##')"
  state="$(docker inspect --format '{{.State.Status}}' "$cid" 2>/dev/null)"
  health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}not-configured{{end}}' "$cid" 2>/dev/null)"
  if [[ "$state" != "running" ]]; then fail "$svc state=$state"
  elif [[ "$health" == "unhealthy" ]]; then fail "$svc running but unhealthy"
  elif [[ "$health" == "starting" ]]; then warn "$svc running; health check still starting"
  elif [[ "$health" == "not-configured" ]]; then pass "$svc running ($name; no Docker healthcheck configured)"
  else pass "$svc running ($name; health=$health)"
  fi
done

section "API / SCHEDULER IMAGE CONSISTENCY"
API_CID="$(docker compose ps -q api 2>/dev/null | head -n1)"
SCHED_CID="$(docker compose ps -q scheduler 2>/dev/null | head -n1)"
if [[ -n "$API_CID" && -n "$SCHED_CID" ]]; then
  API_IMAGE="$(docker inspect --format '{{.Image}}' "$API_CID" 2>/dev/null)"
  SCHED_IMAGE="$(docker inspect --format '{{.Image}}' "$SCHED_CID" 2>/dev/null)"
  info "API image: $API_IMAGE"
  info "Scheduler image: $SCHED_IMAGE"
  if [[ -n "$API_IMAGE" && "$API_IMAGE" == "$SCHED_IMAGE" ]]; then
    pass "API and Scheduler image IDs match exactly"
  else
    fail "API and Scheduler image IDs differ"
  fi
else
  fail "Cannot inspect API/Scheduler image IDs"
fi

section "DATABASE AND SIGNAL HISTORY"
DB_CID="$(docker compose ps -q postgres 2>/dev/null | head -n1)"
if [[ -n "$DB_CID" ]]; then
  if docker exec "$DB_CID" pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1; then pass "PostgreSQL accepts connections"; else fail "PostgreSQL readiness check failed"; fi

  SQL="SELECT COUNT(*) || '|' || COALESCE(MIN(id)::text,'') || '|' || COALESCE(MAX(id)::text,'') || '|' || MD5(COALESCE(STRING_AGG(id::text, ',' ORDER BY id),'')) FROM signals_log;"
  SIGNALS="$(docker exec "$DB_CID" psql -U "$DB_USER" -d "$DB_NAME" -Atc "$SQL" 2>/dev/null || true)"
  if [[ "$SIGNALS" =~ ^[0-9]+\| ]]; then info "signals_log snapshot: $SIGNALS"; pass "signals_log readable"; else fail "Could not query signals_log"; fi

  for table in site_settings site_traffic_daily notifications notification_reads signals_log; do
    # Pass the complete SQL as one argument; avoid nested shell expansion of $1.
    exists="$(docker exec "$DB_CID" psql -U "$DB_USER" -d "$DB_NAME" -Atc "SELECT to_regclass('public.${table}') IS NOT NULL;" 2>/dev/null || true)"
    if [[ "$exists" == "t" ]]; then pass "Table public.$table exists"
    elif [[ "$exists" == "f" ]]; then fail "Table public.$table missing"
    else fail "Could not check table public.$table"; fi
  done

  dup_sql="SELECT COUNT(*) FROM (SELECT dedup_key FROM signals_log WHERE result IS NULL AND expired = false AND dedup_key IS NOT NULL GROUP BY dedup_key HAVING COUNT(*) > 1) d;"
  duplicates="$(docker exec "$DB_CID" psql -U "$DB_USER" -d "$DB_NAME" -Atc "$dup_sql" 2>/dev/null || true)"
  if [[ "$duplicates" =~ ^[0-9]+$ ]]; then
    if [[ "$duplicates" == "0" ]]; then
      pass "No duplicate open-signal dedup_key groups"
    else
      fail "Duplicate open-signal groups: $duplicates"
    fi
  else
    warn "Open-signal duplicate check unavailable; inspect schema/columns"
  fi
else
  fail "PostgreSQL container unavailable; database checks skipped"
fi

if [[ -z "$BASELINE_FILE" ]]; then
  BASELINE_FILE="$(find /root -maxdepth 4 -type f -name signals-log-before-deploy.txt -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -n1 | cut -d' ' -f2-)"
fi
if [[ -n "$BASELINE_FILE" && -f "$BASELINE_FILE" && -n "${DB_CID:-}" ]]; then
  IFS='|' read -r bc bmin bmax bhash < "$BASELINE_FILE" || true
  if [[ "${bc:-}" =~ ^[0-9]+$ && "${bmax:-}" =~ ^[0-9]+$ && -n "${bhash:-}" ]]; then
    base_sql="SELECT COUNT(*) || '|' || COALESCE(MIN(id)::text,'') || '|' || COALESCE(MAX(id)::text,'') || '|' || MD5(COALESCE(STRING_AGG(id::text, ',' ORDER BY id),'')) FROM signals_log WHERE id <= $bmax;"
    actual="$(docker exec "$DB_CID" psql -U "$DB_USER" -d "$DB_NAME" -Atc "$base_sql" 2>/dev/null || true)"
    expected="${bc}|${bmin}|${bmax}|${bhash}"
    info "Historical baseline: $BASELINE_FILE"
    if [[ "$actual" == "$expected" ]]; then pass "Historical signals_log through ID $bmax match baseline exactly"
    else fail "Historical signals_log baseline mismatch"; info "Expected: $expected"; info "Actual: $actual"; fi
  else
    warn "Baseline format invalid; expected count|min_id|max_id|md5"
  fi
else
  warn "Historical baseline not found; comparison skipped"
fi

section "PUBLIC AND LOCAL ENDPOINTS"
check_http() {
  local label="$1" url="$2" code
  code="$(curl -k -L -sS --connect-timeout 8 --max-time 20 -o /dev/null -w '%{http_code}' "$url" 2>/dev/null || true)"
  if [[ "$code" =~ ^2[0-9][0-9]$ ]]; then pass "$label returned HTTP $code"
  elif [[ "$code" =~ ^[0-9]{3}$ && "$code" != "000" ]]; then fail "$label returned HTTP $code"
  else fail "$label request failed"; fi
}
check_http "Public API health" "$API_URL"
check_http "Public website" "$WEB_URL"
check_http "Local frontend" "http://127.0.0.1:3000/"

headers="$(curl -k -sS -D - -o /dev/null --connect-timeout 8 --max-time 20 "$API_URL" 2>/dev/null || true)"
if printf '%s' "$headers" | grep -qiE '^cache-control:.*private.*no-store'; then
  pass "API health includes private/no-store cache policy"
else
  warn "API Cache-Control private/no-store header not confirmed"
fi

section "CADDY CONFIGURATION"
CADDY_CID="$(docker compose ps -q caddy 2>/dev/null | head -n1)"
if [[ -n "$CADDY_CID" ]]; then
  if docker exec "$CADDY_CID" caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1; then pass "Caddy configuration validates"; else fail "Caddy configuration validation failed"; fi
else
  fail "Caddy container unavailable"
fi

section "DISK SPACE"
line="$(df -P "$ROOT" 2>/dev/null | tail -n1)"
if [[ -n "$line" ]]; then
  read -r _ size used avail usepct mount <<< "$line"
  info "Filesystem: size=$size used=$used available=$avail usage=$usepct mount=$mount"
  pct="${usepct%%%}"
  if [[ "$pct" =~ ^[0-9]+$ ]]; then
    if (( pct >= 90 )); then fail "Disk usage critical: $pct%"
    elif (( pct >= 80 )); then warn "Disk usage high: $pct%"
    else pass "Disk usage below 80%"; fi
  else
    warn "Could not parse disk usage"
  fi
fi

section "SUMMARY"
printf 'PASS: %d | WARN: %d | FAIL: %d | INFO: %d\n' "$PASS" "$WARN" "$FAIL" "$INFO"
if (( FAIL > 0 )); then printf 'RESULT: ISSUES FOUND — investigate [FAIL] items.\n'; exit 1
elif (( WARN > 0 )); then printf 'RESULT: COMPLETED WITH WARNINGS — review [WARN] items.\n'; exit 0
else printf 'RESULT: ALL CHECKS PASSED.\n'; exit 0; fi
