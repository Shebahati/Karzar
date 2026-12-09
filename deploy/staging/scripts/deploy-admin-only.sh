#!/usr/bin/env bash
# Admin-only VPS deploy for karzar_admin. Never touches karzar_shop, API, Postgres, or Redis.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=admin-only-deploy-lib.sh
source "${SCRIPT_DIR}/admin-only-deploy-lib.sh"

GITHUB_SHA="${GITHUB_SHA:-}"
KARZAR_ADMIN_IMAGE="${KARZAR_ADMIN_IMAGE:-}"
MODE="${MODE:-validate-only}"
ADMIN_BASE="${ADMIN_BASE:-http://127.0.0.1:3001}"

usage() {
  echo "Usage: MODE=validate-only|deploy GITHUB_SHA=<sha> KARZAR_ADMIN_IMAGE=<image> bash $0" >&2
}

if [[ -z "$GITHUB_SHA" || -z "$KARZAR_ADMIN_IMAGE" ]]; then
  usage
  exit 1
fi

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

VALIDATE_EPHEMERAL=0
if [[ "$MODE" == "validate-only" ]]; then
  STATE_DIR="${KARZAR_ADMIN_VALIDATE_STATE_DIR:-$(karzar_admin_ephemeral_validate_dir)}"
  VALIDATE_EPHEMERAL=1
  echo "DIAG validate-only ephemeral state dir=${STATE_DIR} (chmod 0700; removed on exit unless KARZAR_ADMIN_VALIDATE_STATE_DIR set)"
else
  STATE_DIR="${KARZAR_ADMIN_DEPLOY_STATE_DIR:-/opt/karzar/state/admin-only-${GITHUB_SHA}}"
fi
karzar_admin_secure_state_dir "$STATE_DIR"

if [[ "$VALIDATE_EPHEMERAL" -eq 1 && -z "${KARZAR_ADMIN_VALIDATE_STATE_DIR:-}" ]]; then
  trap 'rm -rf "$STATE_DIR"' EXIT
fi

CENSUS_BEFORE="${STATE_DIR}/containers.census.before"
karzar_admin_capture_container_census "$CENSUS_BEFORE"

HAS_PREVIOUS=0
PREVIOUS_ADMIN_IMAGE="none"
PREVIOUS_ADMIN_IMAGE_ID="none"

if docker inspect "$KARZAR_ADMIN_CONTAINER" >/dev/null 2>&1; then
  HAS_PREVIOUS=1
  karzar_admin_capture_run_spec "$KARZAR_ADMIN_CONTAINER" "$STATE_DIR"
  karzar_admin_verify_rollback_prerequisites "$STATE_DIR" || {
    echo "VERIFY=FAIL rollback image not recoverable before deploy" >&2
    exit 1
  }
  karzar_admin_validate_deploy_spec "${STATE_DIR}/run-spec.json" || {
    echo "VERIFY=FAIL existing admin runtime unsupported" >&2
    exit 1
  }
  PREVIOUS_ADMIN_IMAGE="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_ref'])")"
  PREVIOUS_ADMIN_IMAGE_ID="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_id'])")"
fi

cat >"${STATE_DIR}/rollback.env.tmp.$$" <<EOF
HAS_PREVIOUS=${HAS_PREVIOUS}
PREVIOUS_ADMIN_IMAGE=${PREVIOUS_ADMIN_IMAGE}
PREVIOUS_ADMIN_IMAGE_ID=${PREVIOUS_ADMIN_IMAGE_ID}
REQUESTED_ADMIN_IMAGE=${KARZAR_ADMIN_IMAGE}
REQUESTED_SHA=${GITHUB_SHA}
EOF
chmod 0600 "${STATE_DIR}/rollback.env.tmp.$$"
mv -f "${STATE_DIR}/rollback.env.tmp.$$" "${STATE_DIR}/rollback.env"

echo "VERIFY=OK preflight admin-only image=${KARZAR_ADMIN_IMAGE} sha=${GITHUB_SHA} mode=${MODE}"
echo "DIAG previous_admin_image=${PREVIOUS_ADMIN_IMAGE}"
echo "DIAG previous_admin_image_id=${PREVIOUS_ADMIN_IMAGE_ID}"

if [[ "$MODE" == "validate-only" ]]; then
  karzar_admin_assert_unrelated_unchanged "$CENSUS_BEFORE"
  echo "VERIFY=OK validate-only complete (no containers mutated; census audit at ${CENSUS_BEFORE})"
  exit 0
fi

: "${ADMIN_SESSION_SECRET:?ADMIN_SESSION_SECRET is required for deploy mode}"

if [[ "${HAS_PREVIOUS}" != "1" ]]; then
  echo "DEPLOY_BLOCKED no existing ${KARZAR_ADMIN_CONTAINER} for safe replacement" >&2
  exit 5
fi

rollback_admin() {
  local reason="$1"
  echo "ROLLBACK_BEGIN reason=${reason}" >&2
  # shellcheck disable=SC1091
  source "${STATE_DIR}/rollback.env"
  if [[ "${HAS_PREVIOUS:-0}" != "1" ]]; then
    echo "ROLLBACK_FAILED no previous container spec" >&2
    return 2
  fi
  if ! karzar_admin_verify_rollback_prerequisites "$STATE_DIR"; then
    echo "ROLLBACK_FAILED rollback prerequisites missing" >&2
    return 2
  fi
  if ! karzar_admin_restore_run_spec "$STATE_DIR"; then
    echo "ROLLBACK_FAILED restore failed" >&2
    return 2
  fi
  if ! python3 "$SCRIPT_DIR/admin_container_spec.py" verify-live-mounts "$STATE_DIR/run-spec.json"; then
    echo "ROLLBACK_FAILED restored admin mounts mismatch" >&2
    return 2
  fi
  if ! karzar_admin_wait_http_readiness "$ADMIN_BASE"; then
    echo "ROLLBACK_FAILED restored admin not ready" >&2
    return 2
  fi
  echo "ROLLBACK_OK image_id=${PREVIOUS_ADMIN_IMAGE_ID}"
  return 0
}

DEPLOY_FAILED=0
on_deploy_err() {
  DEPLOY_FAILED=1
  echo "DEPLOY_FAILED during admin switch" >&2
  if rollback_admin "deploy_error"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
}
trap on_deploy_err ERR

if ! karzar_admin_switch_from_spec "$STATE_DIR" "$KARZAR_ADMIN_IMAGE"; then
  echo "DEPLOY_FAILED switch_from_spec" >&2
  trap - ERR
  if rollback_admin "start_failed"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
fi

if ! karzar_admin_wait_http_readiness "$ADMIN_BASE"; then
  trap - ERR
  if rollback_admin "readiness_failed"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
fi

trap - ERR

if ! python3 "$SCRIPT_DIR/admin_container_spec.py" verify-live-mounts "$STATE_DIR/run-spec.json"; then
  if rollback_admin "mount_verification_failed"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
fi

karzar_admin_assert_unrelated_unchanged "$CENSUS_BEFORE" || {
  echo "DEPLOY_FAILED isolation check after deploy" >&2
  if rollback_admin "isolation_breach"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
}

karzar_admin_capture_container_census "${STATE_DIR}/containers.census.after"
echo "VERIFY=OK admin-only deploy complete"
