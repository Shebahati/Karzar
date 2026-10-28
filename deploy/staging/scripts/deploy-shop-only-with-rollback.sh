#!/usr/bin/env bash
# Storefront-only (karzar_shop) image swap with rollback. Does NOT touch lathe_* or karzar_admin.
#
# Requires explicit owner authorization before running on production:
#   KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY=1
#
# Usage (on VPS — scripts under /opt/karzar/Karzar/deploy/staging/scripts):
#   KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY=1 \
#   KARZAR_SHOP_IMAGE=karzar-shop:sha-d0db312cd0db8bd320d54e53c32119a1e733c972 \
#   EXPECTED_SHOP_REVISION=d0db312cd0db8bd320d54e53c32119a1e733c972 \
#   EXPECTED_SHOP_IMAGE_ID=sha256:9d5d5de418a834ec4416ba0d0e83e4c10fae1e8f52ec114551ee99cf8b973493 \
#   bash /opt/karzar/Karzar/deploy/staging/scripts/deploy-shop-only-with-rollback.sh
set -euo pipefail

if [[ "${KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY:-}" != "1" ]]; then
  echo "FATAL: set KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY=1 after explicit owner approval" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
# shellcheck source=frontend-image-lib.sh
source "${SCRIPT_DIR}/frontend-image-lib.sh"
# shellcheck source=shop-deploy-lib.sh
source "${SCRIPT_DIR}/shop-deploy-lib.sh"

: "${KARZAR_SHOP_IMAGE:?set KARZAR_SHOP_IMAGE}"
EXPECTED_SHOP_REVISION="${EXPECTED_SHOP_REVISION:-}"
EXPECTED_SHOP_IMAGE_ID="${EXPECTED_SHOP_IMAGE_ID:-}"
CONTAINER_NAME="${KARZAR_SHOP_CONTAINER:-karzar_shop}"
HOST_BIND="${KARZAR_SHOP_HOST_BIND:-127.0.0.1:3000:3000}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
ROLLBACK_NAME="${CONTAINER_NAME}_rollback_${TS}"
DEPLOY_SUCCEEDED=0
ROLLBACK_DONE=0
ROLLBACK_CONTAINER_READY=0

bash "${SCRIPT_DIR}/verify-shop-deploy-preflight.sh"

if ! docker image inspect "$KARZAR_SHOP_IMAGE" >/dev/null 2>&1; then
  echo "FATAL: missing image ${KARZAR_SHOP_IMAGE}" >&2
  exit 3
fi

ACTUAL_ID="$(docker image inspect --format '{{.Id}}' "$KARZAR_SHOP_IMAGE")"
ACTUAL_REV="$(karzar_docker_image_revision "$KARZAR_SHOP_IMAGE")"
echo "TARGET image=${KARZAR_SHOP_IMAGE} id=${ACTUAL_ID} revision=${ACTUAL_REV:-unknown}"

if [[ -n "$EXPECTED_SHOP_IMAGE_ID" && "$ACTUAL_ID" != "$EXPECTED_SHOP_IMAGE_ID" ]]; then
  echo "FATAL: image id mismatch expected=${EXPECTED_SHOP_IMAGE_ID} actual=${ACTUAL_ID}" >&2
  exit 4
fi
if [[ -n "$EXPECTED_SHOP_REVISION" ]]; then
  karzar_verify_image_revision "$KARZAR_SHOP_IMAGE" "$EXPECTED_SHOP_REVISION" || exit 5
fi

if ! docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "FATAL: container ${CONTAINER_NAME} not found" >&2
  exit 6
fi

PREV_IMAGE="$(docker inspect "$CONTAINER_NAME" --format '{{.Config.Image}}')"
PREV_STATUS="$(docker inspect "$CONTAINER_NAME" --format '{{.State.Status}}')"
echo "ROLLBACK_TARGET container=${CONTAINER_NAME} image=${PREV_IMAGE} status=${PREV_STATUS}"

container_exists() {
  docker ps -a --format '{{.Names}}' | grep -qx "$1"
}

verify_rollback_container_running() {
  local status image
  if ! container_exists "$CONTAINER_NAME"; then
    echo "FATAL: rollback left ${CONTAINER_NAME} missing" >&2
    return 1
  fi
  status="$(docker inspect "$CONTAINER_NAME" --format '{{.State.Status}}')"
  if [[ "$status" != "running" ]]; then
    echo "FATAL: rollback container ${CONTAINER_NAME} status=${status} (expected running)" >&2
    return 1
  fi
  image="$(docker inspect "$CONTAINER_NAME" --format '{{.Config.Image}}')"
  if [[ "$image" != "$PREV_IMAGE" ]]; then
    echo "FATAL: rollback image mismatch expected=${PREV_IMAGE} actual=${image}" >&2
    return 1
  fi
  echo "ROLLBACK_VERIFIED container=${CONTAINER_NAME} image=${image} status=running"
  return 0
}

rollback() {
  if [[ "$ROLLBACK_DONE" == "1" ]]; then
    return 0
  fi
  ROLLBACK_DONE=1
  echo "ROLLING BACK STOREFRONT" >&2

  if [[ "$ROLLBACK_CONTAINER_READY" != "1" ]]; then
    if container_exists "$CONTAINER_NAME"; then
      docker start "$CONTAINER_NAME" 2>/dev/null || true
      verify_rollback_container_running || return 1
      return 0
    fi
    echo "FATAL: no rollback container and ${CONTAINER_NAME} absent — manual recovery required" >&2
    return 1
  fi

  if ! container_exists "$ROLLBACK_NAME"; then
    echo "FATAL: rollback container ${ROLLBACK_NAME} missing — refusing to remove ${CONTAINER_NAME}" >&2
    return 1
  fi

  if container_exists "$CONTAINER_NAME"; then
    docker rm -f "$CONTAINER_NAME" 2>/dev/null || true
  fi

  if ! docker rename "$ROLLBACK_NAME" "$CONTAINER_NAME"; then
    echo "FATAL: failed to rename ${ROLLBACK_NAME} -> ${CONTAINER_NAME}" >&2
    return 1
  fi

  if ! docker start "$CONTAINER_NAME"; then
    echo "FATAL: failed to start rollback container ${CONTAINER_NAME}" >&2
    return 1
  fi

  verify_rollback_container_running
}

fail_deploy() {
  local code="$1"
  rollback || exit 9
  exit "$code"
}

trap 'if [[ "${DEPLOY_SUCCEEDED}" != "1" && "${ROLLBACK_DONE}" != "1" ]]; then rollback || exit 9; fi' EXIT

if ! docker stop "$CONTAINER_NAME"; then
  echo "FATAL: docker stop ${CONTAINER_NAME} failed — aborting without rename" >&2
  exit 20
fi

if ! docker rename "$CONTAINER_NAME" "$ROLLBACK_NAME"; then
  echo "FATAL: docker rename failed — restarting stopped ${CONTAINER_NAME}" >&2
  docker start "$CONTAINER_NAME" || true
  exit 21
fi
ROLLBACK_CONTAINER_READY=1

if ! docker run -d --name "$CONTAINER_NAME" --restart unless-stopped \
  -p "$HOST_BIND" "$KARZAR_SHOP_IMAGE"; then
  echo "FATAL: failed to start ${CONTAINER_NAME}" >&2
  fail_deploy 7
fi

export SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
export WAIT_DOCKER_CONTAINER="$CONTAINER_NAME"
export READINESS_DEADLINE_SEC="${READINESS_DEADLINE_SEC:-180}"

if ! bash "${SCRIPT_DIR}/wait-staging-http.sh" shop "${SHOP_BASE}/" 200; then
  docker logs --tail=200 "$CONTAINER_NAME" >&2 || true
  fail_deploy 8
fi

if ! bash "${SCRIPT_DIR}/verify-shop-dasqua-smoke.sh"; then
  fail_deploy 10
fi

if ! bash "${SCRIPT_DIR}/verify-shop-dasqua-render.sh"; then
  fail_deploy 11
fi

DEPLOY_SUCCEEDED=1
echo "SHOP_DEPLOY_OK container=${CONTAINER_NAME} image=${KARZAR_SHOP_IMAGE} rollback_container=${ROLLBACK_NAME}"
echo "Acceptance: DASQUA_SMOKE=PASS and DASQUA_RENDER_ACCEPTANCE=PASS on ${SHOP_BASE}"
