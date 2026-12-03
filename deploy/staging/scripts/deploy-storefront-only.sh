#!/usr/bin/env bash
# Storefront-only VPS validate/deploy for karzar_shop. Never touches Admin/Backend/DB.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

export KARZAR_STOREFRONT_SCRIPTS_DIR="$SCRIPT_DIR"

usage() {
  echo "Usage: MODE=validate-only|deploy GITHUB_SHA=<sha> bash $0" >&2
}

: "${GITHUB_SHA:?GITHUB_SHA is required}"
EXPECTED_SHA="${EXPECTED_SHA:-$GITHUB_SHA}"
MODE="${MODE:-validate-only}"

if [[ "$EXPECTED_SHA" != "$GITHUB_SHA" ]]; then
  echo "EXPECTED_SHA mismatch" >&2
  exit 1
fi
if [[ "$MODE" != "validate-only" && "$MODE" != "deploy" ]]; then
  usage
  exit 1
fi

karzar_assert_sha40 "$GITHUB_SHA"
karzar_ensure_git_mirror_for_sha "$GITHUB_SHA"
karzar_assert_commit_on_main "$GITHUB_SHA"
karzar_assert_checkout_hotfix_in_release "$GITHUB_SHA"
karzar_refuse_storefront_downgrade "$GITHUB_SHA"

HANDOFF_DIR="$(karzar_storefront_only_incoming_dir "$GITHUB_SHA")"
mkdir -p "$HANDOFF_DIR"
STATE_DIR="${HANDOFF_DIR}/state"
karzar_storefront_secure_state_dir "$STATE_DIR"
# Invalidate earlier success evidence before touching any handoff or rollback state.
karzar_storefront_record_artifact_status "$STATE_DIR" attempt_started "$GITHUB_SHA" "$MODE" || exit 1

if [[ -n "${ARTIFACT_DIR:-}" ]]; then
  karzar_storefront_copy_artifact_from_dir "$ARTIFACT_DIR" "$HANDOFF_DIR" || exit 1
fi

bundle_digest="$(karzar_verify_storefront_only_bundle_digest "$HANDOFF_DIR")"
marker="${HANDOFF_DIR}/${KARZAR_STOREFRONT_ONLY_MARKER}"
karzar_assert_storefront_only_handoff_marker "$GITHUB_SHA" "$bundle_digest" "$HANDOFF_DIR" || {
  echo "VERIFY=FAIL handoff marker consistency" >&2
  exit 1
}

SHOP_TAG="${KARZAR_SF_HANDOFF_SHOP}"

if [[ "${KARZAR_SKIP_DOCKER_LOAD:-}" != "1" ]]; then
  docker load -i "${HANDOFF_DIR}/${KARZAR_STOREFRONT_ONLY_BUNDLE}"
fi

karzar_verify_image_revision "$SHOP_TAG" "$GITHUB_SHA"
karzar_verify_checkout_acquisition_disabled_in_image "$SHOP_TAG"

docker_root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || echo /var/lib/docker)"
avail_kb="$(df -Pk "$docker_root" | awk 'NR==2 {print $4}')"
if [[ "${avail_kb:-0}" -lt 2097152 ]]; then
  echo "VERIFY=FAIL insufficient disk under ${docker_root}" >&2
  exit 1
fi

karzar_capture_unrelated_container_ids > "${STATE_DIR}/unrelated-containers.before"

HAS_PREVIOUS=0
if karzar_shop_container_exists; then
  HAS_PREVIOUS=1
  karzar_storefront_capture_run_spec "$KARZAR_SHOP_CONTAINER" "$STATE_DIR"
  karzar_storefront_verify_rollback_prerequisites "$STATE_DIR"
  # Explicitly require the persistent, readonly home-layout bind BEFORE any swap.
  # The snapshot uses effective .Mounts as HostConfig.Binds may be empty.
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" require-home-layout "${STATE_DIR}/run-spec.json"
  prev_image="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_ref'])")"
  prev_id="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_id'])")"
else
  prev_image="none"
  prev_id="none"
fi

cat > "${STATE_DIR}/rollback.env.tmp.$$" <<EOF
HAS_PREVIOUS=${HAS_PREVIOUS}
PREVIOUS_SHOP_IMAGE=${prev_image}
PREVIOUS_SHOP_IMAGE_ID=${prev_id}
REQUESTED_SHOP_IMAGE=${SHOP_TAG}
REQUESTED_SHA=${GITHUB_SHA}
EOF
chmod 0600 "${STATE_DIR}/rollback.env.tmp.$$"
mv -f "${STATE_DIR}/rollback.env.tmp.$$" "${STATE_DIR}/rollback.env"

echo "DIAG previous_shop_image=${prev_image}"
echo "DIAG previous_shop_image_id=${prev_id}"
echo "DIAG requested_shop_image=${SHOP_TAG}"

if ! karzar_run_candidate_smoke "$SHOP_TAG"; then
  karzar_cleanup_own_candidate_container || true
  exit 1
fi

karzar_write_storefront_only_handoff_marker "$HANDOFF_DIR" "$GITHUB_SHA" "$bundle_digest" "$SHOP_TAG" "$MODE"

if [[ "$MODE" == "validate-only" ]]; then
  echo "STOREFRONT_ONLY_VALIDATE_OK sha=${GITHUB_SHA}"
  exit 0
fi

running_rev="$(karzar_running_shop_revision)"
if [[ "$running_rev" == "$GITHUB_SHA" ]]; then
  echo "STOREFRONT_ONLY_ALREADY_DEPLOYED sha=${GITHUB_SHA}"
  exit 0
fi

rollback_shop() {
  local reason="$1"
  echo "ROLLBACK_BEGIN reason=${reason}" >&2
  # shellcheck disable=SC1091
  source "${STATE_DIR}/rollback.env"
  if [[ "${HAS_PREVIOUS:-0}" != "1" ]]; then
    echo "ROLLBACK_FAILED no previous container spec recorded" >&2
    return 2
  fi
  if ! karzar_storefront_verify_rollback_prerequisites "$STATE_DIR"; then
    echo "ROLLBACK_FAILED rollback prerequisites missing" >&2
    return 2
  fi
  if ! karzar_storefront_restore_run_spec "$STATE_DIR"; then
    echo "ROLLBACK_FAILED restore command failed" >&2
    return 2
  fi
  if ! python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" verify-live-layout "${STATE_DIR}/run-spec.json" "$KARZAR_SHOP_CONTAINER"; then
    echo "ROLLBACK_FAILED restored shop lost home-layout mount" >&2
    return 2
  fi
  if ! karzar_run_shop_readiness "$KARZAR_SHOP_CONTAINER" "$KARZAR_LIVE_SHOP_BASE" shop_rollback; then
    echo "ROLLBACK_FAILED restored container not ready on ${KARZAR_LIVE_SHOP_BASE}" >&2
    return 2
  fi
  echo "ROLLBACK_OK image_id=${PREVIOUS_SHOP_IMAGE_ID}"
  return 0
}

switch_live_shop() {
  if [[ "${HAS_PREVIOUS:-0}" != "1" ]]; then
    echo "DEPLOY_BLOCKED no existing production karzar_shop for safe replacement" >&2
    exit 5
  fi
  if ! karzar_storefront_switch_live_from_spec "$STATE_DIR" "$SHOP_TAG"; then
    return 1
  fi
  return 0
}

if ! switch_live_shop; then
  echo "DEPLOY_FAILED start karzar_shop" >&2
  if rollback_shop "start_failed"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
fi

if ! karzar_assert_running_shop_revision "$GITHUB_SHA"; then
  rollback_shop "revision_mismatch_after_switch" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

if ! python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" verify-live-layout "${STATE_DIR}/run-spec.json" "$KARZAR_SHOP_CONTAINER"; then
  rollback_shop "home_layout_mount_mismatch" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

if ! karzar_run_shop_readiness "$KARZAR_SHOP_CONTAINER" "$KARZAR_LIVE_SHOP_BASE" shop_live; then
  rollback_shop "readiness_failed" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

if ! karzar_run_shop_smoke live "$KARZAR_LIVE_SHOP_BASE"; then
  rollback_shop "smoke_failed" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

karzar_assert_unrelated_containers_unchanged "${STATE_DIR}/unrelated-containers.before"

if ! karzar_assert_running_shop_revision "$GITHUB_SHA"; then
  echo "VERIFY=FAIL post-deploy shop revision mismatch" >&2
  exit 1
fi

# Record success only after every live gate and the unrelated-container check.
# A metadata failure is a retention HOLD, not a reason to report a live swap failed.
if lifecycle_container_id="$(docker inspect --type container --format '{{.Id}}' "$KARZAR_SHOP_CONTAINER")" &&
   lifecycle_image_id="$(docker inspect --type container --format '{{.Image}}' "$KARZAR_SHOP_CONTAINER")" &&
   lifecycle_requested_id="$(docker image inspect --format '{{.Id}}' "$SHOP_TAG")" &&
   [[ "$lifecycle_image_id" == "$lifecycle_requested_id" ]] &&
   karzar_storefront_record_artifact_status "$STATE_DIR" deploy_success "$GITHUB_SHA" "$MODE" \
      "$bundle_digest" "$lifecycle_image_id" "$lifecycle_container_id"; then
  echo "ARTIFACT_LIFECYCLE=DEPLOY_SUCCESS"
else
  echo "::warning::artifact lifecycle success record unavailable; retain bundle"
fi

echo "STOREFRONT_ONLY_DEPLOY_OK sha=${GITHUB_SHA} image=${SHOP_TAG} previous=${prev_image}"
