#!/usr/bin/env bash
# Local selftests for Storefront-only deploy safety (no docker production mutations).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"
WF="${ROOT}/.github/workflows/deploy-storefront-only.yml"
DEPLOY_SH="${SCRIPT_DIR}/deploy-storefront-only.sh"

fail() {
  echo "SELFTEST FAIL: $*" >&2
  exit 1
}

pass() {
  echo "SELFTEST OK: $*"
}

[[ -f "$WF" ]] || fail "missing workflow"
grep -q 'workflow_dispatch' "$WF" || fail "must be workflow_dispatch only"
! grep -qE '^on:\s*$' "$WF" || true
grep -q 'pull_request:' "$WF" && fail "must not trigger on pull_request" || true
grep -q 'deploy-live' "$WF" || fail "must use deploy-live concurrency"
grep -q 'validate-only' "$WF" || fail "must support validate-only"
grep -q 'expected_sha' "$WF" || fail "must require expected_sha"
grep -q 'deploy-storefront-only' "$WF" || fail "must require deploy confirmation text"
grep -q 'environment: production' "$WF" || fail "deploy job needs production environment"
grep -q 'KARZAR_DEPLOY_FREEZE' "$WF" || fail "must check deploy freeze"
grep -q 'NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION' "$WF" || fail "checkout flag must be declared"
grep -q '"false"' "$WF" || fail "checkout flag must stay false"
grep -q 'karzar_shop' "$WF" || fail "must target karzar_shop"
pass "workflow static guards"

for forbidden in deploy-backend.sh deploy-frontend.sh deploy-frontend-build-local.sh; do
  if grep -q "$forbidden" "$DEPLOY_SH"; then
    fail "deploy-storefront-only.sh must not call ${forbidden}"
  fi
done
if grep -q 'karzar_admin' "$DEPLOY_SH" && grep -q 'docker rm -f karzar_admin' "$DEPLOY_SH"; then
  fail "must not remove karzar_admin"
fi
pass "deploy script scope guards"

# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"
TMP="$(mktemp -d)"
bundle="${TMP}/storefront-only-image.tar"
echo test > "$bundle"
digest="$(sha256sum "$bundle" | awk '{print $1}')"
printf '%s  storefront-only-image.tar\n' "$digest" > "${TMP}/storefront-only-image.sha256"
out="$(karzar_verify_storefront_only_bundle_digest "$TMP")"
[[ "$out" == "$digest" ]] || fail "digest helper"
pass "bundle integrity helper"

grep -q 'validate-only' "$DEPLOY_SH" || fail "deploy script must honor validate-only"
grep -q 'ROLLBACK_' "$DEPLOY_SH" || fail "deploy script must implement rollback markers"
grep -q 'MANUAL_RECOVERY_REQUIRED' "$DEPLOY_SH" || fail "deploy script must surface manual recovery"
pass "rollback markers present"

bash "${SCRIPT_DIR}/test-storefront-only-deploy-behavior.sh" || fail "behavior tests failed"
bash "${SCRIPT_DIR}/test-candidate-readiness-errexit.sh" || fail "candidate readiness regression failed"
bash "${SCRIPT_DIR}/test-verify-checkout-in-image-docker.sh" || fail "docker checkout verifier failed"
pass "executable behavior tests"

pass "all storefront-only selftests"
