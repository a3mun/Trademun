#!/usr/bin/env bash
# Isolated read-only guard tests for safe_production_deploy.sh.
set -Eeuo pipefail

SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/safe_production_deploy.sh"
ROOT="$(mktemp -d)"
trap 'rm -rf "$ROOT"' EXIT

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
pass() { printf 'PASS: %s\n' "$*"; }

prepare_fixture() {
  local change_kind="$1"
  APP="$ROOT/app-$change_kind"
  BIN="$ROOT/bin-$change_kind"
  mkdir -p "$APP" "$BIN"
  git -C "$APP" init -q -b main
  git -C "$APP" config user.name "Trademun CI"
  git -C "$APP" config user.email "ci@example.invalid"
  printf '.env\n' > "$APP/.gitignore"
  printf 'APP_ENV=test\n' > "$APP/.env"
  printf 'baseline\n' > "$APP/README.md"
  git -C "$APP" add .gitignore README.md
  git -C "$APP" commit -qm "baseline"
  local base
  base="$(git -C "$APP" rev-parse HEAD)"

  git init -q --bare "$ROOT/remote-$change_kind.git"
  git -C "$APP" remote add origin "$ROOT/remote-$change_kind.git"
  git -C "$APP" push -q -u origin main

  if [[ "$change_kind" == "schema-change" ]]; then
    mkdir -p "$APP/api"
    printf 'class Example: pass\n' > "$APP/api/models.py"
    git -C "$APP" add api/models.py
  else
    printf 'target change\n' >> "$APP/README.md"
    git -C "$APP" add README.md
  fi
  git -C "$APP" commit -qm "target"
  TARGET="$(git -C "$APP" rev-parse HEAD)"
  git -C "$APP" push -q origin main
  git -C "$APP" reset -q --hard "$base"
  git -C "$APP" fetch -q origin main

  cat > "$BIN/docker" <<'DOCKER'
#!/usr/bin/env bash
set -Eeuo pipefail
if [[ "$1" == "compose" ]]; then
  case "$2" in
    version|config) exit 0 ;;
    ps) printf 'cid-%s\n' "$4"; exit 0 ;;
    *) exit 0 ;;
  esac
fi
if [[ "$1" == "inspect" ]]; then
  format="$3"
  object="$4"
  case "$format" in
    '{{.State.Status}}') printf 'running\n' ;;
    '{{.Image}}')
      if [[ "${MOCK_IMAGE_MISMATCH:-0}" == "1" && "$object" == "trademun-scheduler" ]]; then
        printf 'sha256:different\n'
      else
        printf 'sha256:shared\n'
      fi
      ;;
    '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}')
      printf '%s\n' "${MOCK_PG_HEALTH:-healthy}"
      ;;
    *) printf 'unexpected inspect format: %s\n' "$format" >&2; exit 2 ;;
  esac
  exit 0
fi
printf 'unexpected docker invocation\n' >&2
exit 2
DOCKER
  chmod +x "$BIN/docker"
}

run_check() {
  env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" \
    MOCK_IMAGE_MISMATCH="${MOCK_IMAGE_MISMATCH:-0}" \
    MOCK_PG_HEALTH="${MOCK_PG_HEALTH:-healthy}" \
    bash "$SCRIPT_PATH" --check "$TARGET"
}

expect_pass() {
  local scenario="$1"
  prepare_fixture "$scenario"
  run_check >/dev/null || fail "$scenario should pass"
  pass "$scenario preflight"
}

expect_fail() {
  local scenario="$1" expected="$2"
  prepare_fixture "$scenario"
  shift 2
  local output status
  set +e
  output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" "$@" bash "$SCRIPT_PATH" --check "$TARGET" 2>&1)"
  status=$?
  set -e
  [[ "$status" -ne 0 ]] || fail "$scenario unexpectedly passed"
  [[ "$output" == *"$expected"* ]] || fail "$scenario failed for the wrong reason: $output"
  pass "$scenario guard"
}

expect_pass valid

prepare_fixture wrong-branch
git -C "$APP" checkout -q -b feature/wrong
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" bash "$SCRIPT_PATH" --check "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Expected branch 'main'"* ]] || fail "wrong branch guard"
pass "wrong branch guard"

prepare_fixture missing-env
rm "$APP/.env"
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" bash "$SCRIPT_PATH" --check "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Expected a regular"* ]] || fail "missing env guard"
pass "missing env guard"

prepare_fixture unknown-file
printf 'untracked\n' > "$APP/unexpected.tmp"
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" bash "$SCRIPT_PATH" --check "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Unrecognized untracked path"* ]] || fail "unknown untracked guard"
pass "unknown untracked guard"

expect_fail image-mismatch "Live API and Scheduler Image IDs differ; stop and investigate." MOCK_IMAGE_MISMATCH=1
expect_fail postgres-unhealthy "PostgreSQL is not healthy" MOCK_PG_HEALTH=starting

prepare_fixture schema-change
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" bash "$SCRIPT_PATH" --check "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Schema, migration, Compose, or Caddy change detected"* ]] || fail "schema gate: status=$status output=$output"
pass "schema change gate"

# Regression: archive validation must not pipe tar into grep -q under pipefail.
ARCHIVE_ROOT="$(mktemp -d)"
mkdir -p "$ARCHIVE_ROOT/data"
printf 'APP_ENV=test\n' > "$ARCHIVE_ROOT/.env"
for index in {1..20}; do
  printf 'fixture %s\n' "$index" > "$ARCHIVE_ROOT/data/file-$index.txt"
done
tar -czf "$ARCHIVE_ROOT/runtime-env.tar.gz" -C "$ARCHIVE_ROOT" .env data
tar -tzf "$ARCHIVE_ROOT/runtime-env.tar.gz" > "$ARCHIVE_ROOT/archive-entries.txt" ||
  fail "runtime/env archive listing should succeed"
grep -Eq '(^|/)\.env$' "$ARCHIVE_ROOT/archive-entries.txt" ||
  fail "runtime/env archive should contain .env"
grep -Fq 'ARCHIVE_ENTRIES=' "$SCRIPT_PATH" ||
  fail "deployment script must materialize archive listing"
grep -Fq 'runtime-env-entries.txt' "$SCRIPT_PATH" ||
  fail "deployment script must validate .env from the listing file"
rm -rf "$ARCHIVE_ROOT"
pass "runtime/env archive validation avoids SIGPIPE"

# Apply mode must reject a missing/mismatched CI approval marker before any lock or mutation.
prepare_fixture missing-ci-marker
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" bash "$SCRIPT_PATH" --apply "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Verify required CI checks are green"* ]] ||
  fail "apply must require the exact CI approval marker"
pass "apply CI approval marker gate"

# Isolated lock contention and non-root guards; fake id/flock never touch host services.
prepare_fixture lock-contention
cat > "$BIN/id" <<'ID'
#!/usr/bin/env bash
printf '0\\n'
ID
cat > "$BIN/flock" <<'FLOCK'
#!/usr/bin/env bash
exit 1
FLOCK
chmod +x "$BIN/id" "$BIN/flock"
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" TRADEMUN_CI_APPROVED_SHA="$TARGET" TRADEMUN_DEPLOY_LOCK="$APP/deploy.lock" bash "$SCRIPT_PATH" --apply "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"Another Trademun deployment holds the lock"* ]] ||
  fail "apply must stop when the deployment lock is held"
pass "apply deployment lock gate"

prepare_fixture non-root-apply
cat > "$BIN/id" <<'ID'
#!/usr/bin/env bash
printf '1001\\n'
ID
cat > "$BIN/flock" <<'FLOCK'
#!/usr/bin/env bash
exit 0
FLOCK
chmod +x "$BIN/id" "$BIN/flock"
set +e
output="$(env PATH="$BIN:$PATH" TRADEMUN_ROOT="$APP" TRADEMUN_CI_APPROVED_SHA="$TARGET" TRADEMUN_DEPLOY_LOCK="$APP/deploy.lock" bash "$SCRIPT_PATH" --apply "$TARGET" 2>&1)"
status=$?
set -e
[[ "$status" -ne 0 && "$output" == *"--apply must run as root"* ]] ||
  fail "apply must refuse a non-root caller"
pass "apply root permission gate"

printf 'All safe deployment guard tests passed.\\n'
