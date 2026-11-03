#!/usr/bin/env bash
# Executable behavior tests for Storefront-only deploy (mocked docker/curl; no production).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"
FIXTURE="${SCRIPT_DIR}/test-fixtures/karzar_shop_inspect.json"
MOCK_BIN="$(mktemp -d)"
LOG="${MOCK_BIN}/curl.log"
: > "$LOG"

fail() { echo "BEHAVIOR FAIL: $*" >&2; exit 1; }
pass() { echo "BEHAVIOR OK: $*"; }

# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

[[ -f "$FIXTURE" ]] || fail "missing inspect fixture"

cat > "${MOCK_BIN}/curl" <<'CURL'
#!/usr/bin/env bash
url=""
outfile=""
prev=""
has_write_code=0
for arg in "$@"; do
  if [[ "$prev" == "-o" ]]; then outfile="$arg"; fi
  if [[ "$arg" == "-w" ]]; then has_write_code=1; fi
  if [[ "$arg" == http://* || "$arg" == https://* ]]; then url="$arg"; fi
  prev="$arg"
done
echo "$*" >> "${LOG:-/dev/null}"
if [[ "$has_write_code" -eq 1 ]]; then
  echo 200
  exit 0
fi
if [[ -n "$outfile" && "$outfile" != "/dev/null" ]]; then
  if [[ "$url" == *".js"* ]]; then
    printf '%s' 'CHECKOUT_SEND_ACQUISITION:!1' > "$outfile"
  else
    printf '%s' '<html><script src="/_next/static/chunks/app.js"></script></html>' > "$outfile"
  fi
elif [[ "$url" == http://127.0.0.1:* ]]; then
  if [[ "$url" == *".js"* ]]; then
    printf '%s' 'CHECKOUT_SEND_ACQUISITION:!1'
  else
    printf '%s' '<html><script src="/_next/static/chunks/app.js"></script></html>'
  fi
fi
echo 200
CURL
chmod +x "${MOCK_BIN}/curl"
export PATH="${MOCK_BIN}:${PATH}"
export LOG

if SHOP_BASE="" API_READY_URL="https://api.karzartools.com/ready" bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" candidate 2>/dev/null; then
  fail "smoke must require SHOP_BASE"
fi
pass "smoke requires SHOP_BASE"

: > "$LOG"
export KARZAR_SKIP_CHECKOUT_BAKE_VERIFY=1
SHOP_BASE="http://127.0.0.1:3010" API_READY_URL="https://api.karzartools.com/ready" \
  bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" candidate >/dev/null
grep -q 'https://api.karzartools.com/ready' "$LOG" || fail "smoke must hit API /ready root"
grep -q 'api.karzartools.com/api/v1/ready' "$LOG" && fail "smoke must not use /api/v1/ready"
grep -q '127.0.0.1:3010' "$LOG" || fail "candidate smoke must use 3010"
pass "smoke candidate URL + API ready endpoint"

cat > "${MOCK_BIN}/docker" <<'DOCKER'
#!/usr/bin/env bash
if [[ "${1:-}" == "inspect" && "${2:-}" == "karzar_shop" ]]; then
  if [[ "${*}" == *"State.Status"* ]]; then
    echo running
    exit 0
  fi
  if [[ "${*}" == *"org.opencontainers.image.revision"* ]]; then
    echo testrev
    exit 0
  fi
fi
exit 0
DOCKER
chmod +x "${MOCK_BIN}/docker"

: > "$LOG"
SHOP_BASE="http://127.0.0.1:3000" API_READY_URL="https://api.karzartools.com/ready" \
  bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" live >/dev/null
grep -q '127.0.0.1:3000' "$LOG" || fail "live smoke must use 3000"
pass "smoke live URL"

run_line="$(python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" print-run "${SCRIPT_DIR}/test-fixtures/run-spec.json")"
echo "$run_line" | grep -q '127.0.0.1:3000:3000' || fail "restore must preserve production port binding"
echo "$run_line" | grep -q 'unless-stopped' || fail "restore must preserve restart policy"
echo "$run_line" | grep -q 'sha256:previmage' || fail "restore must use captured image id"
pass "rollback run argv from captured spec"

grep -Fq 'entrypoint node' "${SCRIPT_DIR}/storefront-only-deploy-lib.sh" || fail "checkout verifier must use node entrypoint"
grep -q 'verify-storefront-checkout-in-image.mjs' "${SCRIPT_DIR}/storefront-only-deploy-lib.sh" || fail "checkout verifier script missing"
pass "checkout verifier uses node script path"

grep -q 'KARZAR_CANDIDATE_SHOP_BASE' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must name candidate base"
grep -q 'KARZAR_LIVE_SHOP_BASE' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must name live base"
grep -q 'karzar_ensure_git_mirror_for_sha' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must refresh git mirror"
grep -q 'karzar_storefront_restore_run_spec' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must restore via run spec"
grep -q 'ensure-git-mirror.sh' "${ROOT}/.github/workflows/deploy-storefront-only.yml" || fail "workflow must call ensure-git-mirror"
pass "deploy + workflow mirror and URL constants"

mirror_default="$(karzar_git_mirror_path)"
[[ "$mirror_default" == *"/opt/karzar/mirror/Karzar.git" ]] || fail "mirror default path must match ensure-git-mirror"
pass "git mirror path aligned"

pass "all storefront-only behavior tests"
