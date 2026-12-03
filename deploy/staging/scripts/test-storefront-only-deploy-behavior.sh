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

run_line="$(python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" print-run-with-image "${SCRIPT_DIR}/test-fixtures/run-spec.json" "karzar-shop:sha-new")"
echo "$run_line" | grep -q '127.0.0.1:3000:3000' || fail "deploy-new must preserve production port binding"
echo "$run_line" | grep -q 'unless-stopped' || fail "deploy-new must preserve restart policy"
echo "$run_line" | grep -q 'karzar-shop:sha-new' || fail "deploy-new must use requested image"
echo "$run_line" | grep -q 'org.opencontainers.image.revision' && fail "deploy-new must not copy stale OCI revision labels"
pass "deploy-new preserves runtime spec without stale OCI labels"

restore_line="$(python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" print-run "${SCRIPT_DIR}/test-fixtures/run-spec.json")"
echo "$restore_line" | grep -q 'org.opencontainers.image.revision=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' \
  || fail "rollback restore must preserve previous OCI revision label"
pass "rollback restore keeps previous OCI revision label"

grep -q -- '--input-type=module' "${SCRIPT_DIR}/storefront-only-deploy-lib.sh" || fail "checkout verifier must use node --input-type=module"
pass "checkout verifier uses node module stdin invocation"

grep -q 'karzar_run_candidate_smoke' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must use karzar_run_candidate_smoke"
grep -q 'karzar_storefront_switch_live_from_spec' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must switch live via captured spec"
grep -q 'karzar_assert_storefront_only_handoff_marker' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must verify handoff marker consistency"
grep -q 'karzar_storefront_copy_artifact_from_dir' "${SCRIPT_DIR}/deploy-storefront-only.sh" || fail "deploy must fail on artifact copy errors"
pass "deploy script safety hooks present"

mirror_default="$(karzar_git_mirror_path)"
[[ "$mirror_default" == *"/opt/karzar/mirror/Karzar.git" ]] || fail "mirror default path must match ensure-git-mirror"
pass "git mirror path aligned"

HAND_TMP="$(mktemp -d)"
echo test > "${HAND_TMP}/storefront-only-image.tar"
good_digest="$(sha256sum "${HAND_TMP}/storefront-only-image.tar" | awk '{print $1}')"
printf '%s  storefront-only-image.tar\n' "$good_digest" > "${HAND_TMP}/storefront-only-image.sha256"
karzar_write_storefront_only_handoff_marker "$HAND_TMP" "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" "deadbeef" "karzar-shop:sha-bad" "package"
if karzar_assert_storefront_only_handoff_marker "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" "$good_digest" "$HAND_TMP" 2>/dev/null; then
  fail "stale handoff marker must be rejected"
fi
pass "stale handoff marker rejected"

STATE_PERM="$(mktemp -d)"
chmod 0755 "$STATE_PERM"
python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" capture karzar_shop "${STATE_PERM}/run-spec.json" "${STATE_PERM}/rollback-karzar_shop.json" 2>/dev/null && \
  fail "capture without docker must fail" || true
# Permissions via direct helper test in pytest; check secure state dir here.
karzar_storefront_secure_state_dir "${STATE_PERM}/nested"
perm="$(stat -c '%a' "${STATE_PERM}/nested")"
[[ "$perm" == "700" ]] || fail "state dir must be mode 0700"
pass "secure state directory permissions"

# Content-identical copies must not replace the canonical inode; a corrupt
# source and symlink destination must not modify existing files.
COPY_SRC="$(mktemp -d)"
COPY_DST="$(mktemp -d)"
echo payload > "${COPY_SRC}/storefront-only-image.tar"
copy_digest="$(sha256sum "${COPY_SRC}/storefront-only-image.tar" | awk '{print $1}')"
printf '%s  storefront-only-image.tar\n' "$copy_digest" > "${COPY_SRC}/storefront-only-image.sha256"
test_sha="$(printf 'a%.0s' {1..40})"
karzar_write_storefront_only_handoff_marker "$COPY_SRC" "$test_sha" "$copy_digest" "karzar-shop:sha-$test_sha" package
karzar_storefront_copy_artifact_from_dir "$COPY_SRC" "$COPY_DST" || fail "initial copy"
copy_inode="$(stat -c '%i' "${COPY_DST}/storefront-only-image.tar")"
karzar_storefront_copy_artifact_from_dir "$COPY_SRC" "$COPY_DST" || fail "repeated copy"
[[ "$(stat -c '%i' "${COPY_DST}/storefront-only-image.tar")" == "$copy_inode" ]] || fail "identical bundle replaced"
echo corrupt >> "${COPY_SRC}/storefront-only-image.tar"
if karzar_storefront_copy_artifact_from_dir "$COPY_SRC" "$COPY_DST"; then fail "corrupt source accepted"; fi
[[ "$(karzar_verify_storefront_only_bundle_digest "$COPY_DST")" == "$copy_digest" ]] || fail "destination changed on corrupt source"
cp -- "${COPY_DST}/storefront-only-image.tar" "${COPY_SRC}/storefront-only-image.tar"
mv -- "${COPY_DST}/storefront-only-image.tar" "${COPY_DST}/saved.tar"
ln -s saved.tar "${COPY_DST}/storefront-only-image.tar"
if karzar_storefront_copy_artifact_from_dir "$COPY_SRC" "$COPY_DST"; then fail "symlink destination accepted"; fi
[[ -L "${COPY_DST}/storefront-only-image.tar" ]] || fail "symlink destination changed"
pass "artifact reuse, corruption and symlink guard"

LIFECYCLE="$(mktemp -d)"
test_id="$(printf 'b%.0s' {1..64})"
karzar_storefront_record_artifact_status "$LIFECYCLE" attempt_started "$test_sha" deploy || fail "attempt record"
karzar_storefront_record_artifact_status "$LIFECYCLE" deploy_success "$test_sha" deploy "$copy_digest" "sha256:$test_id" "$test_id" || fail "success record"
grep -qx 'status=deploy_success' "$LIFECYCLE/artifact-lifecycle.env" || fail "success absent"
[[ "$(stat -c '%a' "$LIFECYCLE/artifact-lifecycle.env")" == 600 ]] || fail "record permissions"
karzar_storefront_record_artifact_status "$LIFECYCLE" attempt_started "$test_sha" validate-only || fail "attempt invalidation"
grep -qx 'status=attempt_started' "$LIFECYCLE/artifact-lifecycle.env" || fail "old success not invalidated"
if karzar_storefront_record_artifact_status "$LIFECYCLE" deploy_success "$test_sha" validate-only "$copy_digest" "sha256:$test_id" "$test_id"; then fail "validation marked deployed"; fi
rm -rf -- "$COPY_SRC" "$COPY_DST" "$LIFECYCLE"
pass "artifact lifecycle record and invalidation"

pass "all storefront-only behavior tests"
