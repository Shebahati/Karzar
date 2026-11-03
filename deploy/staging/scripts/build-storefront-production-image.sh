#!/usr/bin/env bash
# Build immutable karzar-shop:sha-<GITHUB_SHA> for production (Storefront only).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

: "${GITHUB_SHA:?GITHUB_SHA is required}"
karzar_assert_sha40 "$GITHUB_SHA"

ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
SHOP_DIR="${ROOT}/frontend/Storefront"
DOCKERFILE="${ROOT}/deploy/staging/frontend/Dockerfile.storefront"
SHOP_TAG="$(karzar_storefront_only_shop_tag "$GITHUB_SHA")"

NEXT_PUBLIC_USE_MOCK="${NEXT_PUBLIC_USE_MOCK:-false}"
NEXT_PUBLIC_API_BASE_URL="${NEXT_PUBLIC_API_BASE_URL:-https://api.karzartools.com/api/v1}"
NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-https://www.karzartools.com}"
NEXT_PUBLIC_SEO_INDEXABLE="${NEXT_PUBLIC_SEO_INDEXABLE:-true}"
NEXT_PUBLIC_GA_MEASUREMENT_ID="${NEXT_PUBLIC_GA_MEASUREMENT_ID:-G-NT8ZT3G6HC}"
NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION="${NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION:-false}"
NPM_REGISTRY="${NPM_REGISTRY:-https://registry.npmjs.org/}"
GIT_REVISION="$GITHUB_SHA"
IMAGE_SOURCE="${IMAGE_SOURCE:-$KARZAR_IMAGE_SOURCE_DEFAULT}"
IMAGE_CREATED="${IMAGE_CREATED:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"

[[ -d "$SHOP_DIR" ]] || { echo "missing Storefront at ${SHOP_DIR}" >&2; exit 1; }

export FRONTEND_ROOT="${ROOT}/frontend"
bash "${SCRIPT_DIR}/prepare-frontend-build-source.sh"

if [[ "${KARZAR_SKIP_DOCKER_BUILD:-}" == "1" ]]; then
  echo "KARZAR_SKIP_DOCKER_BUILD=1 — skipping docker build"
  exit 0
fi

cache_from=()
cache_to=()
if [[ -n "${GITHUB_ACTIONS:-}" && "${KARZAR_USE_GHA_CACHE:-1}" == "1" ]]; then
  cache_from=(--cache-from "type=gha,scope=karzar-storefront-prod")
  cache_to=(--cache-to "type=gha,mode=max,scope=karzar-storefront-prod")
fi

echo "Building ${SHOP_TAG} (checkout acquisition send=${NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION}) ..."
docker buildx build \
  --load \
  "${cache_from[@]}" \
  "${cache_to[@]}" \
  -f "$DOCKERFILE" \
  --build-arg "GIT_REVISION=${GIT_REVISION}" \
  --build-arg "IMAGE_SOURCE=${IMAGE_SOURCE}" \
  --build-arg "IMAGE_CREATED=${IMAGE_CREATED}" \
  --build-arg "NPM_REGISTRY=${NPM_REGISTRY}" \
  --build-arg "NEXT_PUBLIC_USE_MOCK=${NEXT_PUBLIC_USE_MOCK}" \
  --build-arg "NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}" \
  --build-arg "NEXT_PUBLIC_SITE_URL=${NEXT_PUBLIC_SITE_URL}" \
  --build-arg "NEXT_PUBLIC_SEO_INDEXABLE=${NEXT_PUBLIC_SEO_INDEXABLE}" \
  --build-arg "NEXT_PUBLIC_GA_MEASUREMENT_ID=${NEXT_PUBLIC_GA_MEASUREMENT_ID}" \
  --build-arg "NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION=${NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION}" \
  -t "$SHOP_TAG" \
  "$SHOP_DIR"

karzar_verify_image_revision "$SHOP_TAG" "$GITHUB_SHA"
karzar_verify_checkout_acquisition_disabled_in_image "$SHOP_TAG"

echo "STOREFRONT_IMAGE_BUILT tag=${SHOP_TAG} sha=${GITHUB_SHA}"
