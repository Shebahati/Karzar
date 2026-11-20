#!/usr/bin/env bash
# Restart Storefront (:3000) + Admin (:3001) from prebuilt images on staging.
# Canonical Deploy Staging loads images via load-incoming-frontend-images.sh first.
# VPS npm/docker build: deploy-frontend-build-local.sh only.
#
# Required env:
#   FRONTEND_ROOT  — path containing Storefront/ and admin-panel/ (existence check)
#   NEXT_PUBLIC_API_BASE_URL
#   ADMIN_SESSION_SECRET — runtime only (never baked into images)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
# shellcheck source=frontend-image-lib.sh
source "${SCRIPT_DIR}/frontend-image-lib.sh"

: "${FRONTEND_ROOT:?Set FRONTEND_ROOT to the frontend repo root}"
: "${NEXT_PUBLIC_API_BASE_URL:?Set NEXT_PUBLIC_API_BASE_URL}"
: "${ADMIN_SESSION_SECRET:?Set ADMIN_SESSION_SECRET (min 32 chars)}"
if [[ "${#ADMIN_SESSION_SECRET}" -lt 32 ]]; then
  echo "ADMIN_SESSION_SECRET must be at least 32 characters" >&2
  exit 1
fi

if [[ "${KARZAR_REQUIRE_PREBUILT_FRONTEND_IMAGES:-}" == "1" ]]; then
  : "${GITHUB_SHA:?GITHUB_SHA required for prebuilt frontend deploy}"
  SHOP_IMAGE="${KARZAR_SHOP_IMAGE:-$(karzar_frontend_shop_image_tag "$GITHUB_SHA")}"
  ADMIN_IMAGE="${KARZAR_ADMIN_IMAGE:-$(karzar_frontend_admin_image_tag "$GITHUB_SHA")}"
else
  SHOP_IMAGE="${KARZAR_SHOP_IMAGE:-$(karzar_staging_shop_alias)}"
  ADMIN_IMAGE="${KARZAR_ADMIN_IMAGE:-$(karzar_staging_admin_alias)}"
fi

SHOP_DIR="$FRONTEND_ROOT/Storefront"
ADMIN_DIR="$FRONTEND_ROOT/admin-panel"
[[ -d "$SHOP_DIR" && -d "$ADMIN_DIR" ]] || { echo "Missing Storefront or admin-panel under FRONTEND_ROOT" >&2; exit 1; }

# This legacy script recreates both containers without preserving runtime mounts.
# Once Home Layout uses a host-persisted bind, fail closed instead of silently
# breaking Admin-to-Storefront publication on a future deployment.
karzar_block_unsafe_home_layout_replacement() {
  local name
  for name in karzar_shop karzar_admin; do
    if ! docker inspect "$name" >/dev/null 2>&1; then
      continue
    fi
    if docker inspect "$name" \
      --format '{{range .Mounts}}{{println .Destination}}{{end}}' 2>/dev/null \
      | grep -Fxq '/app/runtime/home-layout'; then
      echo "DEPLOY_BLOCKED: $name has a persistent Home Layout mount. This legacy script would discard it." >&2
      echo "Use a validated, mount-preserving service deploy procedure with rollback." >&2
      exit 5
    fi
    if docker inspect "$name" \
      --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null \
      | grep -q '^HOME_LAYOUT_SHARED_DIR='; then
      echo "DEPLOY_BLOCKED: $name uses HOME_LAYOUT_SHARED_DIR, which this legacy deploy would discard." >&2
      exit 5
    fi
  done
}

karzar_block_unsafe_home_layout_replacement

karzar_print_frontend_deploy_diagnostics() {
  local attempted_shop="$1"
  local attempted_admin="$2"
  echo "DIAG previous_shop_image=$(docker inspect karzar_shop --format '{{.Config.Image}}' 2>/dev/null || echo none)"
  echo "DIAG previous_admin_image=$(docker inspect karzar_admin --format '{{.Config.Image}}' 2>/dev/null || echo none)"
  echo "DIAG attempted_shop_image=${attempted_shop}"
  echo "DIAG attempted_admin_image=${attempted_admin}"
  docker ps -a --filter name=karzar_shop --filter name=karzar_admin --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}' 2>/dev/null || true
}

# Fail closed: both images must exist (and match SHA when prebuilt) before any container replacement.
if ! docker image inspect "$SHOP_IMAGE" >/dev/null 2>&1; then
  echo "ERROR: shop image not present: ${SHOP_IMAGE}" >&2
  karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"
  exit 1
fi
if ! docker image inspect "$ADMIN_IMAGE" >/dev/null 2>&1; then
  echo "ERROR: admin image not present: ${ADMIN_IMAGE}" >&2
  karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"
  exit 1
fi

if [[ "${KARZAR_REQUIRE_PREBUILT_FRONTEND_IMAGES:-}" == "1" ]]; then
  karzar_verify_image_revision "$SHOP_IMAGE" "$GITHUB_SHA" || exit 1
  karzar_verify_image_revision "$ADMIN_IMAGE" "$GITHUB_SHA" || exit 1
fi

echo "Deploying frontends (shop=${SHOP_IMAGE}, admin=${ADMIN_IMAGE}) ..."
karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"

if ! docker rm -f karzar_shop 2>/dev/null; then true; fi
if ! docker run -d --name karzar_shop --restart unless-stopped \
  -p 127.0.0.1:3000:3000 "$SHOP_IMAGE"; then
  echo "ERROR: failed to start karzar_shop" >&2
  karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"
  exit 1
fi

if ! docker rm -f karzar_admin 2>/dev/null; then true; fi
if ! docker run -d --name karzar_admin --restart unless-stopped \
  -p 127.0.0.1:3001:3001 \
  -e PORT=3001 \
  -e "ADMIN_SESSION_SECRET=$ADMIN_SESSION_SECRET" \
  "$ADMIN_IMAGE"; then
  echo "ERROR: failed to start karzar_admin after shop restart" >&2
  karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"
  exit 1
fi

echo "Frontends containers started; waiting for HTTP readiness ..."
SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
ADMIN_BASE="${ADMIN_BASE:-http://127.0.0.1:3001}"
if ! bash "$ROOT_DIR/deploy/staging/scripts/wait-staging-frontends.sh"; then
  karzar_print_frontend_deploy_diagnostics "$SHOP_IMAGE" "$ADMIN_IMAGE"
  exit 1
fi
echo "Frontends up on 127.0.0.1:3000 (shop) and :3001 (admin)"
