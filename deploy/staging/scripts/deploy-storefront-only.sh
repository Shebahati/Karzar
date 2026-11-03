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
mkdir -p "$STATE_DIR"

if [[ -n "${ARTIFACT_DIR:-}" ]]; then
  cp -f "${ARTIFACT_DIR}/${KARZAR_STOREFRONT_ONLY_BUNDLE}" "$HANDOFF_DIR/" 2>/dev/null || true
  cp -f "${ARTIFACT_DIR}/${KARZAR_STOREFRONT_ONLY_CHECKSUM}" "$HANDOFF_DIR/" 2>/dev/null || true
  cp -f "${ARTIFACT_DIR}/${KARZAR_STOREFRONT_ONLY_MARKER}" "$HANDOFF_DIR/" 2>/dev/null || true
fi

bundle_digest="$(karzar_verify_storefront_only_bundle_digest "$HANDOFF_DIR")"
marker="${HANDOFF_DIR}/${KARZAR_STOREFRONT_ONLY_MARKER}"
karzar_read_storefront_only_handoff_marker "$marker" || {
  echo "VERIFY=FAIL handoff marker" >&2
  exit 1
}
if [[ "$KARZAR_SF_HANDOFF_SHA" != "$GITHUB_SHA" ]]; then
  echo "VERIFY=FAIL marker sha mismatch" >&2
  exit 1
fi

SHOP_TAG="${KARZAR_SF_HANDOFF_SHOP:-$(karzar_storefront_only_shop_tag "$GITHUB_SHA")}"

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
  prev_image="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_ref'])")"
  prev_id="$(python3 -c "import json;print(json.load(open('${STATE_DIR}/run-spec.json'))['image_id'])")"
else
  prev_image="none"
  prev_id="none"
fi

cat > "${STATE_DIR}/rollback.env" <<EOF
HAS_PREVIOUS=${HAS_PREVIOUS}
PREVIOUS_SHOP_IMAGE=${prev_image}
PREVIOUS_SHOP_IMAGE_ID=${prev_id}
REQUESTED_SHOP_IMAGE=${SHOP_TAG}
REQUESTED_SHA=${GITHUB_SHA}
EOF

echo "DIAG previous_shop_image=${prev_image}"
echo "DIAG previous_shop_image_id=${prev_id}"
echo "DIAG requested_shop_image=${SHOP_TAG}"

karzar_cleanup_own_candidate_container() {
  docker rm -f "$KARZAR_SHOP_CANDIDATE_NAME" 2>/dev/null || true
}

run_candidate_smoke() {
  trap karzar_cleanup_own_candidate_container EXIT
  karzar_cleanup_own_candidate_container
  if ! docker run -d --name "$KARZAR_SHOP_CANDIDATE_NAME" \
    -p "$KARZAR_SHOP_CANDIDATE_PUBLISH" \
    "$SHOP_TAG"; then
    echo "VERIFY=FAIL candidate container start" >&2
    return 1
  fi
  karzar_run_shop_readiness "$KARZAR_SHOP_CANDIDATE_NAME" "$KARZAR_CANDIDATE_SHOP_BASE" shop_candidate
  karzar_run_shop_smoke candidate "$KARZAR_CANDIDATE_SHOP_BASE"
  trap - EXIT
  karzar_cleanup_own_candidate_container
}

if ! run_candidate_smoke; then
  karzar_cleanup_own_candidate_container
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
  if ! karzar_run_shop_readiness "$KARZAR_SHOP_CONTAINER" "$KARZAR_LIVE_SHOP_BASE" shop_rollback; then
    echo "ROLLBACK_FAILED restored container not ready on ${KARZAR_LIVE_SHOP_BASE}" >&2
    return 2
  fi
  echo "ROLLBACK_OK image_id=${PREVIOUS_SHOP_IMAGE_ID}"
  return 0
}

switch_live_shop() {
  if [[ "${HAS_PREVIOUS:-0}" == "1" ]]; then
    karzar_storefront_verify_rollback_prerequisites "$STATE_DIR" || {
      echo "DEPLOY_BLOCKED rollback prerequisites failed before live switch" >&2
      exit 5
    }
  fi
  docker rm -f "$KARZAR_SHOP_CONTAINER" 2>/dev/null || true
  if ! docker run -d --name "$KARZAR_SHOP_CONTAINER" --restart unless-stopped \
    -p "$KARZAR_SHOP_PUBLISH" "$SHOP_TAG"; then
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

echo "STOREFRONT_ONLY_DEPLOY_OK sha=${GITHUB_SHA} image=${SHOP_TAG} previous=${prev_image}"
