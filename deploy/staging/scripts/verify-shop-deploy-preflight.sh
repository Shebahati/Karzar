#!/usr/bin/env bash
# Verify deploy scripts and acceptance tooling exist BEFORE any container mutation.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=shop-deploy-lib.sh
source "${SCRIPT_DIR}/shop-deploy-lib.sh"

KARZAR_REPO_ROOT="${KARZAR_REPO_ROOT:-$(cd "${SCRIPT_DIR}/../../.." && pwd)}"

required=(
  "${SCRIPT_DIR}/deploy-shop-only-with-rollback.sh"
  "${SCRIPT_DIR}/verify-shop-dasqua-smoke.sh"
  "${SCRIPT_DIR}/verify-shop-dasqua-render.sh"
  "${SCRIPT_DIR}/wait-staging-http.sh"
  "${SCRIPT_DIR}/frontend-image-lib.sh"
  "${SCRIPT_DIR}/shop-deploy-lib.sh"
)

for path in "${required[@]}"; do
  if [[ ! -f "$path" ]]; then
    echo "FATAL: missing deploy script: $path" >&2
    exit 2
  fi
done

if [[ ! -x "${SCRIPT_DIR}/deploy-shop-only-with-rollback.sh" ]]; then
  echo "FATAL: deploy-shop-only-with-rollback.sh is not executable" >&2
  exit 2
fi

karzar_assert_playwright_render_ready || exit 3

echo "SHOP_DEPLOY_PREFLIGHT_OK repo_root=${KARZAR_REPO_ROOT} script_dir=${SCRIPT_DIR}"
