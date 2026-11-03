#!/usr/bin/env bash
# Proves candidate readiness failure blocks validation (bash conditional errexit context).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"
MOCK_BIN="$(mktemp -d)"

fail() { echo "CANDIDATE-TEST FAIL: $*" >&2; exit 1; }
pass() { echo "CANDIDATE-TEST OK: $*"; }

# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

cat > "${MOCK_BIN}/docker" <<'DOCKER'
#!/usr/bin/env bash
case "${1:-}" in
  inspect)
    if [[ "${2:-}" == "karzar_shop_candidate" ]]; then
      if [[ "${*}" == *"candidate_owner"* ]]; then
        echo test-owner
        exit 0
      fi
      exit 0
    fi
    exit 1
    ;;
  run)
    if [[ "${*}" == *"karzar_shop_candidate"* && "${*}" == *"-d"* ]]; then
      echo cid
      exit 0
    fi
    exit 0
    ;;
  rm)
    exit 0
    ;;
esac
exit 0
DOCKER
chmod +x "${MOCK_BIN}/docker"

cat > "${MOCK_BIN}/wait-fail.sh" <<'WAIT'
#!/usr/bin/env bash
echo "wait failed" >&2
exit 1
WAIT
chmod +x "${MOCK_BIN}/wait-fail.sh"

cat > "${MOCK_BIN}/curl" <<'CURL'
#!/usr/bin/env bash
echo 200
CURL
chmod +x "${MOCK_BIN}/curl"

export PATH="${MOCK_BIN}:${PATH}"
export KARZAR_SKIP_CHECKOUT_BAKE_VERIFY=1
export KARZAR_CANDIDATE_RUN_ID="test-owner"
export GITHUB_SHA="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
export KARZAR_WAIT_HTTP_SCRIPT="${MOCK_BIN}/wait-fail.sh"

SMOKE_CALLED=0
karzar_run_shop_smoke() {
  SMOKE_CALLED=1
  return 0
}
export -f karzar_run_shop_smoke

set +e
karzar_run_candidate_smoke "karzar-shop:test" >/dev/null 2>&1
rc=$?
set -e

if [[ "$rc" == "0" ]]; then
  fail "candidate smoke must fail when readiness fails"
fi
if [[ "$SMOKE_CALLED" != "0" ]]; then
  fail "smoke must not run after readiness failure"
fi
pass "readiness failure blocks candidate validation before smoke"

pass "candidate errexit regression complete"
