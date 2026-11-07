#!/usr/bin/env bash
# Admin-only VPS deploy for karzar_admin. Never touches karzar_shop, API, Postgres, or Redis.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=frontend-image-lib.sh
source "${SCRIPT_DIR}/frontend-image-lib.sh"

KARZAR_ADMIN_CONTAINER="${KARZAR_ADMIN_CONTAINER:-karzar_admin}"
KARZAR_ADMIN_PUBLISH="${KARZAR_ADMIN_PUBLISH:-127.0.0.1:3001:3001}"
KARZAR_FORBIDDEN_TOUCH=(karzar_shop lathe_api lathe_postgres lathe_redis)

usage() {
  echo "Usage: MODE=validate-only|deploy GITHUB_SHA=<sha> KARZAR_ADMIN_IMAGE=<image> bash $0" >&2
}

: "${GITHUB_SHA:?GITHUB_SHA is required}"
: "${KARZAR_ADMIN_IMAGE:?KARZAR_ADMIN_IMAGE is required}"
MODE="${MODE:-validate-only}"

if [[ "$MODE" != "validate-only" && "$MODE" != "deploy" ]]; then
  usage
  exit 1
fi

if [[ ! "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]]; then
  echo "VERIFY=FAIL invalid GITHUB_SHA" >&2
  exit 1
fi

karzar_verify_image_revision "$KARZAR_ADMIN_IMAGE" "$GITHUB_SHA" || {
  echo "VERIFY=FAIL admin image revision label mismatch" >&2
  exit 1
}

STATE_DIR="${KARZAR_ADMIN_DEPLOY_STATE_DIR:-/opt/karzar/state/admin-only-${GITHUB_SHA}}"
mkdir -p "$STATE_DIR"

capture_baseline() {
  local out="$1"
  : >"$out"
  local name id
  for name in "${KARZAR_FORBIDDEN_TOUCH[@]}" "$KARZAR_ADMIN_CONTAINER"; do
    id="$(docker inspect "$name" --format '{{.Id}}' 2>/dev/null || echo missing)"
    printf '%s=%s\n' "$name" "$id" >>"$out"
  done
}

assert_isolation() {
  local baseline="$1"
  [[ -f "$baseline" ]] || return 1
  local line name expected actual
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" ]] && continue
    name="${line%%=*}"
    expected="${line#*=}"
    for forbidden in "${KARZAR_FORBIDDEN_TOUCH[@]}"; do
      if [[ "$name" == "$forbidden" && "$expected" != "missing" ]]; then
        actual="$(docker inspect "$name" --format '{{.Id}}' 2>/dev/null || echo missing)"
        if [[ "$actual" != "$expected" ]]; then
          echo "VERIFY=FAIL isolation breach: ${name} changed" >&2
          return 1
        fi
      fi
    done
  done <"$baseline"
}

BASELINE="${STATE_DIR}/containers.before"
capture_baseline "$BASELINE"

if docker inspect "$KARZAR_ADMIN_CONTAINER" >/dev/null 2>&1; then
  docker inspect "$KARZAR_ADMIN_CONTAINER" >"${STATE_DIR}/admin-run-spec.before.json"
  docker image inspect "$(docker inspect "$KARZAR_ADMIN_CONTAINER" --format '{{.Config.Image}}')" \
    >"${STATE_DIR}/admin-image.before.json" 2>/dev/null || true
fi

echo "VERIFY=OK preflight admin-only image=${KARZAR_ADMIN_IMAGE} sha=${GITHUB_SHA} mode=${MODE}"

if [[ "$MODE" == "validate-only" ]]; then
  assert_isolation "$BASELINE"
  echo "VERIFY=OK validate-only complete"
  exit 0
fi

: "${ADMIN_SESSION_SECRET:?ADMIN_SESSION_SECRET is required for deploy mode}"

if ! docker rm -f "$KARZAR_ADMIN_CONTAINER" 2>/dev/null; then true; fi
if ! docker run -d --name "$KARZAR_ADMIN_CONTAINER" --restart unless-stopped \
  -p "$KARZAR_ADMIN_PUBLISH" \
  -e PORT=3001 \
  -e "ADMIN_SESSION_SECRET=$ADMIN_SESSION_SECRET" \
  "$KARZAR_ADMIN_IMAGE"; then
  echo "VERIFY=FAIL failed to start ${KARZAR_ADMIN_CONTAINER}" >&2
  exit 1
fi

export WAIT_DOCKER_CONTAINER="$KARZAR_ADMIN_CONTAINER"
export ADMIN_BASE="${ADMIN_BASE:-http://127.0.0.1:3001}"
if ! bash "$SCRIPT_DIR/wait-staging-http.sh"; then
  echo "VERIFY=FAIL admin HTTP readiness" >&2
  exit 1
fi

assert_isolation "$BASELINE"
capture_baseline "${STATE_DIR}/containers.after"
echo "VERIFY=OK admin-only deploy complete"
