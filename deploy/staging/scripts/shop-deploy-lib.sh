#!/usr/bin/env bash
# Shared helpers for DASQUA shop-only deploy (VPS layout).
set -euo pipefail

karzar_resolve_storefront_root() {
  if [[ -n "${STOREFRONT_ROOT:-}" ]]; then
    if [[ -d "${STOREFRONT_ROOT}" ]]; then
      echo "${STOREFRONT_ROOT}"
      return 0
    fi
    echo "FATAL: STOREFRONT_ROOT not a directory: ${STOREFRONT_ROOT}" >&2
    return 1
  fi

  local repo_root="${KARZAR_REPO_ROOT:-}"
  if [[ -z "$repo_root" ]]; then
    repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
  fi

  local candidate
  for candidate in \
    "/opt/karzar/frontend/Storefront" \
    "${repo_root}/frontend/Storefront"; do
    if [[ -d "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done
  echo "FATAL: Storefront root not found (set STOREFRONT_ROOT=/opt/karzar/frontend/Storefront)" >&2
  return 1
}

karzar_assert_playwright_render_ready() {
  local storefront
  storefront="$(karzar_resolve_storefront_root)" || return 1

  if ! command -v npx >/dev/null 2>&1; then
    echo "FATAL: npx not found — install Node.js on VPS before deploy" >&2
    return 2
  fi
  if [[ ! -d "${storefront}/node_modules/@playwright/test" ]]; then
    echo "FATAL: missing ${storefront}/node_modules/@playwright/test — run npm ci before deploy (no install during swap)" >&2
    return 2
  fi
  if [[ ! -f "${storefront}/playwright.deploy-acceptance.config.ts" ]]; then
    echo "FATAL: missing playwright.deploy-acceptance.config.ts under ${storefront}" >&2
    return 2
  fi
  if [[ ! -f "${storefront}/e2e/dasqua-shop-deploy-acceptance.spec.ts" ]]; then
    echo "FATAL: missing dasqua-shop-deploy-acceptance.spec.ts under ${storefront}" >&2
    return 2
  fi

  export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-${HOME}/.cache/ms-playwright}"
  local dry
  dry="$(cd "${storefront}" && npx playwright install --dry-run chromium 2>&1 || true)"
  if ! grep -qiE 'already installed|is already|browser is already' <<<"$dry"; then
    if ! find "${PLAYWRIGHT_BROWSERS_PATH}" -maxdepth 3 -type f \( -name chrome -o -name headless_shell \) 2>/dev/null | grep -q .; then
      echo "FATAL: Playwright chromium not ready — install before deploy (no auto-install during swap)" >&2
      return 2
    fi
  fi

  echo "PLAYWRIGHT_PREFLIGHT_OK storefront=${storefront}"
  return 0
}
