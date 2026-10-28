#!/usr/bin/env bash
# Browser-level DASQUA PLP acceptance (visible cards + placeholders). Read-only HTTP to SHOP_BASE.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
STOREFRONT_ROOT="${STOREFRONT_ROOT:-${ROOT_DIR}/frontend/Storefront}"
SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"

if [[ ! -d "${STOREFRONT_ROOT}/node_modules/@playwright/test" ]]; then
  echo "FATAL: missing Storefront node_modules — run: cd frontend/Storefront && npm ci" >&2
  exit 2
fi

if ! command -v npx >/dev/null 2>&1; then
  echo "FATAL: npx not found (Node.js required for render acceptance)" >&2
  exit 2
fi

export SHOP_BASE
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-${HOME}/.cache/ms-playwright}"

if [[ "${KARZAR_SKIP_PLAYWRIGHT_INSTALL:-0}" != "1" ]]; then
  (cd "${STOREFRONT_ROOT}" && npx playwright install chromium)
fi

echo "DASQUA_RENDER_ACCEPTANCE shop_base=${SHOP_BASE}"
if ! (cd "${STOREFRONT_ROOT}" && npx playwright test -c playwright.deploy-acceptance.config.ts --reporter=line); then
  echo "DASQUA_RENDER_ACCEPTANCE=FAIL" >&2
  if [[ -n "${WAIT_DOCKER_CONTAINER:-}" ]]; then
    docker logs --tail=200 "$WAIT_DOCKER_CONTAINER" >&2 || true
  fi
  exit 1
fi

echo "DASQUA_RENDER_ACCEPTANCE=PASS shop_base=${SHOP_BASE}"
