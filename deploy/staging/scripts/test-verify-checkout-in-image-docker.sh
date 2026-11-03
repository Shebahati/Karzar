#!/usr/bin/env bash
# Real Docker execution of checkout verifier (Node 22 stdin module path).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"

fail() { echo "DOCKER-VERIFY FAIL: $*" >&2; exit 1; }
pass() { echo "DOCKER-VERIFY OK: $*"; }

if ! command -v docker >/dev/null 2>&1; then
  echo "DOCKER-VERIFY SKIP: docker not available"
  exit 0
fi

# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

build_fixture_image() {
  local tag="$1"
  local chunk_content="$2"
  local dockerfile ctx
  ctx="$(mktemp -d)"
  dockerfile="${ctx}/Dockerfile"
  cat > "$dockerfile" <<EOF
FROM node:22-bookworm-slim
RUN mkdir -p /app/.next/static/chunks && \\
    printf '%s' '${chunk_content}' > /app/.next/static/chunks/main.js
WORKDIR /app
EOF
  docker build -q -f "$dockerfile" -t "$tag" "$ctx" >/dev/null
  rm -rf "$ctx"
}

GOOD_TAG="karzar-checkout-verify-good:local-test"
BAD_TAG="karzar-checkout-verify-bad:local-test"
docker rmi -f "$GOOD_TAG" "$BAD_TAG" 2>/dev/null || true

build_fixture_image "$GOOD_TAG" 'CHECKOUT_SEND_ACQUISITION:!1'
build_fixture_image "$BAD_TAG" 'CHECKOUT_SEND_ACQUISITION:true'

if karzar_verify_checkout_acquisition_disabled_in_image "$GOOD_TAG"; then
  pass "Node verifier succeeds on disabled-acquisition fixture image"
else
  fail "verifier must accept disabled acquisition bundle in Node 22 image"
fi

if karzar_verify_checkout_acquisition_disabled_in_image "$BAD_TAG" >/dev/null 2>&1; then
  fail "verifier must reject acquisition-enabled bundle"
fi
pass "Node verifier rejects enabled-acquisition fixture image"

docker rmi -f "$GOOD_TAG" "$BAD_TAG" 2>/dev/null || true
pass "checkout docker verifier tests complete"
