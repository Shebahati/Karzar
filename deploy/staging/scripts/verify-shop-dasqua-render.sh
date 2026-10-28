#!/usr/bin/env bash
# Browser-level DASQUA PLP acceptance (visible cards + placeholders). Read-only HTTP to SHOP_BASE.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=shop-deploy-lib.sh
source "${SCRIPT_DIR}/shop-deploy-lib.sh"

SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
STOREFRONT_ROOT="$(karzar_resolve_storefront_root)"
karzar_assert_playwright_render_ready || exit 2

export SHOP_BASE
echo "DASQUA_RENDER_ACCEPTANCE shop_base=${SHOP_BASE} storefront=${STOREFRONT_ROOT}"
if ! (cd "${STOREFRONT_ROOT}" && npx playwright test -c playwright.deploy-acceptance.config.ts --reporter=line); then
  echo "DASQUA_RENDER_ACCEPTANCE=FAIL" >&2
  if [[ -n "${WAIT_DOCKER_CONTAINER:-}" ]]; then
    docker logs --tail=200 "$WAIT_DOCKER_CONTAINER" >&2 || true
  fi
  exit 1
fi

echo "DASQUA_RENDER_ACCEPTANCE=PASS shop_base=${SHOP_BASE}"
