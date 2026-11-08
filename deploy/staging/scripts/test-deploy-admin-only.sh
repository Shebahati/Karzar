#!/usr/bin/env bash
# Selftests for admin-only deploy safety (no production docker mutations).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"
DEPLOY_SH="${SCRIPT_DIR}/deploy-admin-only.sh"

fail() {
  echo "SELFTEST FAIL: $*" >&2
  exit 1
}

pass() {
  echo "SELFTEST OK: $*"
}

[[ -f "$DEPLOY_SH" ]] || fail "missing deploy-admin-only.sh"
grep -q 'deploy-frontend.sh' "$DEPLOY_SH" && fail "must not invoke deploy-frontend.sh" || true
if grep -q 'docker rm -f karzar_shop' "$DEPLOY_SH"; then
  fail "must not remove karzar_shop"
fi
grep -q 'admin-only-deploy-lib.sh' "$DEPLOY_SH" || fail "must source admin-only-deploy-lib"
grep -q 'rollback_admin' "$DEPLOY_SH" || fail "must implement rollback"
grep -q 'validate-only' "$DEPLOY_SH" || fail "must support validate-only"
grep -q 'karzar_admin_capture_run_spec' "$DEPLOY_SH" || fail "must capture admin run spec"
grep -q 'MANUAL_RECOVERY_REQUIRED' "$DEPLOY_SH" || fail "must surface manual recovery"
grep -qE 'docker inspect.*>\s*"' "$DEPLOY_SH" && fail "must not persist raw docker inspect to files" || true
grep -qE 'docker inspect.*>\s*[a-zA-Z_/][^d]' "$DEPLOY_SH" && fail "must not persist raw docker inspect to files" || true
grep -q 'restart_count' "${SCRIPT_DIR}/admin-only-deploy-lib.sh" || fail "census must record restart_count"
pass "deploy script static guards"

grep -q 'bash "$wait_sh" admin' "${SCRIPT_DIR}/admin-only-deploy-lib.sh" \
  || fail "lib must invoke wait-staging-http with admin label"
pass "wait-staging-http regression guard"

bash "${SCRIPT_DIR}/test-admin-only-deploy-behavior.sh" || fail "behavior tests"
pass "executable behavior tests"

pass "all admin-only selftests"
