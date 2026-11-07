#!/usr/bin/env bash
# Shared helpers for Admin-only production deploy (karzar_admin). No secrets logged.
set -euo pipefail

if [[ -n "${KARZAR_ADMIN_ONLY_LIB_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
KARZAR_ADMIN_ONLY_LIB_LOADED=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=frontend-image-lib.sh
source "${SCRIPT_DIR}/frontend-image-lib.sh"

KARZAR_ADMIN_CONTAINER="${KARZAR_ADMIN_CONTAINER:-karzar_admin}"
KARZAR_ADMIN_PUBLISH_DEFAULT="127.0.0.1:3001:3001"
KARZAR_UNRELATED_CONTAINERS=(karzar_shop lathe_api lathe_postgres lathe_redis)

karzar_admin_secure_state_dir() {
  local state_dir="${1:?state dir required}"
  mkdir -p "$state_dir"
  chmod 0700 "$state_dir"
}

karzar_admin_ephemeral_validate_dir() {
  mktemp -d "${TMPDIR:-/tmp}/karzar-admin-validate.XXXXXX"
}

karzar_admin_capture_container_census() {
  local out_file="${1:?census file}"
  : >"$out_file"
  chmod 0600 "$out_file"
  local name
  for name in "${KARZAR_UNRELATED_CONTAINERS[@]}" "$KARZAR_ADMIN_CONTAINER"; do
    local id restart started status
    id="$(docker inspect "$name" --format '{{.Id}}' 2>/dev/null || echo missing)"
    restart="$(docker inspect "$name" --format '{{.RestartCount}}' 2>/dev/null || echo -)"
    started="$(docker inspect "$name" --format '{{.State.StartedAt}}' 2>/dev/null || echo -)"
    status="$(docker inspect "$name" --format '{{.State.Status}}' 2>/dev/null || echo missing)"
    printf '%s id=%s restart_count=%s started_at=%s status=%s\n' "$name" "$id" "$restart" "$started" "$status" >>"$out_file"
  done
}

karzar_admin_assert_unrelated_unchanged() {
  local baseline="${1:?baseline census}"
  [[ -f "$baseline" ]] || {
    echo "VERIFY=FAIL missing census baseline" >&2
    return 1
  }
  local name
  for name in "${KARZAR_UNRELATED_CONTAINERS[@]}"; do
    local before
    before="$(grep -E "^${name} " "$baseline" || true)"
    local bid brestart
    bid="$(echo "$before" | sed -n 's/.* id=\([^ ]*\).*/\1/p')"
    brestart="$(echo "$before" | sed -n 's/.* restart_count=\([^ ]*\).*/\1/p')"
    if [[ -z "$bid" || "$bid" == "missing" ]]; then
      continue
    fi
    local aid arestart
    aid="$(docker inspect "$name" --format '{{.Id}}' 2>/dev/null || echo missing)"
    arestart="$(docker inspect "$name" --format '{{.RestartCount}}' 2>/dev/null || echo -)"
    if [[ "$aid" != "$bid" ]]; then
      echo "VERIFY=FAIL isolation breach container id for ${name}" >&2
      return 1
    fi
    if [[ "$arestart" != "$brestart" ]]; then
      echo "VERIFY=FAIL isolation breach restart_count for ${name}" >&2
      return 1
    fi
  done
  return 0
}

karzar_admin_capture_run_spec() {
  local container="${1:?container}"
  local state_dir="${2:?state dir}"
  python3 "${SCRIPT_DIR}/admin_container_spec.py" capture "$container" "${state_dir}/run-spec.json"
}

karzar_admin_verify_rollback_prerequisites() {
  local state_dir="${1:?state dir}"
  python3 "${SCRIPT_DIR}/admin_container_spec.py" verify "${state_dir}/run-spec.json"
}

karzar_admin_validate_deploy_spec() {
  python3 "${SCRIPT_DIR}/admin_container_spec.py" validate-deploy "${1:?run-spec}"
}

karzar_admin_switch_from_spec() {
  local state_dir="${1:?state dir}"
  local new_image="${2:?image}"
  karzar_admin_validate_deploy_spec "${state_dir}/run-spec.json"
  python3 "${SCRIPT_DIR}/admin_container_spec.py" deploy-new "${state_dir}/run-spec.json" "$new_image"
}

karzar_admin_restore_run_spec() {
  local state_dir="${1:?state dir}"
  python3 "${SCRIPT_DIR}/admin_container_spec.py" restore "${state_dir}/run-spec.json"
}

karzar_admin_wait_http_readiness() {
  local admin_base="${1:?url}"
  local wait_sh="${KARZAR_ADMIN_WAIT_HTTP_SCRIPT:-${SCRIPT_DIR}/wait-staging-http.sh}"
  export WAIT_DOCKER_CONTAINER="${KARZAR_ADMIN_CONTAINER}"
  # Regression: wait-staging-http.sh requires service label + URL (see wait-staging-frontends.sh).
  bash "$wait_sh" admin "${admin_base%/}/login" 200
}
