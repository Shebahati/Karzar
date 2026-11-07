#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_SH="${SCRIPT_DIR}/deploy-admin-only.sh"

fail() { echo "FAIL: $*" >&2; exit 1; }

grep -q 'karzar_shop' "$DEPLOY_SH" || fail "must reference karzar_shop for isolation"
grep -q 'KARZAR_FORBIDDEN_TOUCH' "$DEPLOY_SH" || fail "missing forbidden touch list"
if grep -q 'docker rm -f karzar_shop' "$DEPLOY_SH"; then
  fail "must not remove karzar_shop"
fi
if ! grep -q 'assert_isolation' "$DEPLOY_SH"; then
  fail "missing isolation assertion"
fi

echo "PASS deploy-admin-only.sh static checks"
