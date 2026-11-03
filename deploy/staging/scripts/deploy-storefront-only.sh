#!/usr/bin/env bash
# Storefront-only VPS validate/deploy for karzar_shop. Never touches Admin/Backend/DB.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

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

# Disk preflight (require at least 2 GiB free on docker root)
docker_root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || echo /var/lib/docker)"
avail_kb="$(df -Pk "$docker_root" | awk 'NR==2 {print $4}')"
if [[ "${avail_kb:-0}" -lt 2097152 ]]; then
  echo "VERIFY=FAIL insufficient disk under ${docker_root}" >&2
  exit 1
fi

karzar_capture_unrelated_container_ids > "${STATE_DIR}/unrelated-containers.before"

prev_image="$(docker inspect "$KARZAR_SHOP_CONTAINER" --format '{{.Config.Image}}' 2>/dev/null || echo none)"
prev_id="$(docker inspect "$KARZAR_SHOP_CONTAINER" --format '{{.Id}}' 2>/dev/null || echo none)"
docker inspect "$KARZAR_SHOP_CONTAINER" > "${STATE_DIR}/rollback-karzar_shop.json" 2>/dev/null || echo '{}' > "${STATE_DIR}/rollback-karzar_shop.json"
cat > "${STATE_DIR}/rollback.env" <<EOF
PREVIOUS_SHOP_IMAGE=${prev_image}
PREVIOUS_SHOP_CONTAINER_ID=${prev_id}
REQUESTED_SHOP_IMAGE=${SHOP_TAG}
REQUESTED_SHA=${GITHUB_SHA}
EOF

echo "DIAG previous_shop_image=${prev_image}"
echo "DIAG requested_shop_image=${SHOP_TAG}"

# Candidate smoke (temporary container — not production port)
docker rm -f "$KARZAR_SHOP_CANDIDATE_NAME" 2>/dev/null || true
if ! docker run -d --name "$KARZAR_SHOP_CANDIDATE_NAME" \
  -p "$KARZAR_SHOP_CANDIDATE_PUBLISH" \
  "$SHOP_TAG"; then
  echo "VERIFY=FAIL candidate container start" >&2
  exit 1
fi

CANDIDATE_BASE="${CANDIDATE_BASE:-http://127.0.0.1:3010}"
export SHOP_BASE="$CANDIDATE_BASE"
export WAIT_DOCKER_CONTAINER="$KARZAR_SHOP_CANDIDATE_NAME"
bash "${SCRIPT_DIR}/wait-staging-http.sh" shop_candidate "${CANDIDATE_BASE}/" 200
bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" candidate

docker rm -f "$KARZAR_SHOP_CANDIDATE_NAME" 2>/dev/null || true

karzar_write_storefront_only_handoff_marker "$HANDOFF_DIR" "$GITHUB_SHA" "$bundle_digest" "$SHOP_TAG" "$MODE"

if [[ "$MODE" == "validate-only" ]]; then
  echo "STOREFRONT_ONLY_VALIDATE_OK sha=${GITHUB_SHA}"
  exit 0
fi

# --- deploy mode: replace karzar_shop only ---
rollback_shop() {
  local reason="$1"
  echo "ROLLBACK_BEGIN reason=${reason}" >&2
  # shellcheck disable=SC1091
  source "${STATE_DIR}/rollback.env"
  if [[ -z "${PREVIOUS_SHOP_IMAGE:-}" || "$PREVIOUS_SHOP_IMAGE" == "none" ]]; then
    echo "ROLLBACK_FAILED no previous image recorded" >&2
    return 2
  fi
  if ! docker image inspect "$PREVIOUS_SHOP_IMAGE" >/dev/null 2>&1; then
    echo "ROLLBACK_FAILED previous image missing: ${PREVIOUS_SHOP_IMAGE}" >&2
    return 2
  fi
  docker rm -f "$KARZAR_SHOP_CONTAINER" 2>/dev/null || true
  if ! docker run -d --name "$KARZAR_SHOP_CONTAINER" --restart unless-stopped \
    -p "$KARZAR_SHOP_PUBLISH" "$PREVIOUS_SHOP_IMAGE"; then
    echo "ROLLBACK_FAILED could not restart previous image" >&2
    return 2
  fi
  export SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
  export WAIT_DOCKER_CONTAINER="$KARZAR_SHOP_CONTAINER"
  bash "${SCRIPT_DIR}/wait-staging-http.sh" shop "${SHOP_BASE}/" 200 || return 2
  echo "ROLLBACK_OK image=${PREVIOUS_SHOP_IMAGE}"
  return 0
}

if ! docker rm -f "$KARZAR_SHOP_CONTAINER" 2>/dev/null; then true; fi
if ! docker run -d --name "$KARZAR_SHOP_CONTAINER" --restart unless-stopped \
  -p "$KARZAR_SHOP_PUBLISH" "$SHOP_TAG"; then
  echo "DEPLOY_FAILED start karzar_shop" >&2
  if rollback_shop "start_failed"; then
    echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
    exit 3
  fi
  echo "MANUAL_RECOVERY_REQUIRED"
  exit 4
fi

export SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
export WAIT_DOCKER_CONTAINER="$KARZAR_SHOP_CONTAINER"
if ! bash "${SCRIPT_DIR}/wait-staging-http.sh" shop "${SHOP_BASE}/" 200; then
  rollback_shop "readiness_failed" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

if ! bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" live; then
  rollback_shop "smoke_failed" || { echo "MANUAL_RECOVERY_REQUIRED"; exit 4; }
  echo "DEPLOY_RECOVERED_AFTER_ROLLBACK"
  exit 3
fi

karzar_assert_unrelated_containers_unchanged "${STATE_DIR}/unrelated-containers.before"

# Preserve rollback image tag (do not docker rmi previous)
echo "STOREFRONT_ONLY_DEPLOY_OK sha=${GITHUB_SHA} image=${SHOP_TAG} previous=${prev_image}"
