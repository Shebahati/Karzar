#!/usr/bin/env bash
# Executable behavior tests for admin-only deploy (mocked docker/curl; no production).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPT_DIR="${ROOT}/deploy/staging/scripts"
FIXTURE="${SCRIPT_DIR}/test-fixtures/karzar_admin_inspect.json"
MOCK_BIN="$(mktemp -d)"
WAIT_LOG="${MOCK_BIN}/wait.log"
DOCKER_LOG="${MOCK_BIN}/docker.log"
: >"$WAIT_LOG"
: >"$DOCKER_LOG"

fail() { echo "BEHAVIOR FAIL: $*" >&2; exit 1; }
pass() { echo "BEHAVIOR OK: $*"; }

# shellcheck source=admin-only-deploy-lib.sh
source "${SCRIPT_DIR}/admin-only-deploy-lib.sh"

grep -q 'karzar_admin_wait_http_readiness' "${SCRIPT_DIR}/admin-only-deploy-lib.sh" \
  || fail "lib must define karzar_admin_wait_http_readiness"
grep -q 'bash "$wait_sh" admin' "${SCRIPT_DIR}/admin-only-deploy-lib.sh" \
  || fail "regression: wait-staging-http must be called with admin label and URL"
pass "wait-staging-http invocation regression (static)"

TMP_SPEC="$(mktemp -d)"
python3 "${SCRIPT_DIR}/admin_container_spec.py" capture-fixture "$FIXTURE" "${TMP_SPEC}/run-spec.json"
grep -q '__INJECT_FROM_HOST__' "${TMP_SPEC}/run-spec.json" || fail "secret redaction marker"
grep -q 'must-not-appear-in-spec' "${TMP_SPEC}/run-spec.json" && fail "raw secret leaked into spec"
pass "capture redacts secrets"
PYTHONPATH="$SCRIPT_DIR" python3 - "$FIXTURE" <<'PY'
import copy, json, sys
from admin_container_spec import _effective_binds, require_home_layout, _host_options, _runtime_args, _redundant_volumes_from
row = json.load(open(sys.argv[1]))[0]
expected = ["/opt/karzar/state/home-layout:/app/runtime/home-layout:rw"]
assert _effective_binds(row) == expected
require_home_layout({"host_config": {"binds": expected}, "config": {"env": row["Config"]["Env"]}})
legacy = copy.deepcopy(row)
legacy["HostConfig"]["Binds"] = expected
legacy["HostConfig"]["Mounts"] = []
assert _effective_binds(legacy) == expected
for field, value in [("Type", "volume"), ("RW", False), ("Propagation", "shared")]:
    bad = copy.deepcopy(row)
    bad["Mounts"][0][field] = value
    try:
        _effective_binds(bad)
    except RuntimeError:
        pass
    else:
        raise AssertionError("unsafe effective mount accepted: " + field)
try:
    require_home_layout({"host_config": {"binds": []}, "config": {"env": row["Config"]["Env"]}})
except RuntimeError:
    pass
else:
    raise AssertionError("missing shared mount accepted")
print("STRUCTURED_ADMIN_MOUNT_TESTS=PASS")
opts = _host_options(row)
args = _runtime_args(opts)
for flag, value in [("--memory", "536870912"), ("--cpus", "1.500000000"),
                    ("--pids-limit", "256"), ("--security-opt", "no-new-privileges:true"),
                    ("--cap-drop", "ALL"), ("--log-opt", "max-size=10m")]:
    assert any(args[i:i+2] == [flag, value] for i in range(len(args))), flag
assert "--init" in args
for key, value in [("Privileged", True), ("Devices", [{"PathOnHost": "/dev/sda"}]),
                   ("AutoRemove", True), ("LogConfig", {"Type": "syslog", "Config": {}})]:
    bad = copy.deepcopy(row)
    bad["HostConfig"][key] = value
    try:
        _host_options(bad)
    except RuntimeError:
        pass
    else:
        raise AssertionError("unsupported runtime accepted: " + key)
print("ADMIN_RUNTIME_OPTIONS_TESTS=PASS")
assert not _redundant_volumes_from(row)
inherited = copy.deepcopy(row)
inherited["HostConfig"]["VolumesFrom"] = ["historical-source:rw"]
assert _redundant_volumes_from(inherited)
assert _host_options(inherited) == opts
assert "--volumes-from" not in _runtime_args(_host_options(inherited))
for change in ("extra", "mode", "source", "named-volume"):
    bad = copy.deepcopy(inherited)
    if change == "extra":
        other = copy.deepcopy(bad["Mounts"][0])
        other["Destination"] = "/app/runtime/extra"
        bad["Mounts"].append(other)
    elif change == "mode":
        bad["Mounts"][0]["RW"] = False
    elif change == "source":
        bad["Mounts"][0]["Source"] = "/tmp/wrong"
    else:
        bad["Mounts"][0]["Type"] = "volume"
    try:
        _host_options(bad)
    except RuntimeError:
        pass
    else:
        raise AssertionError("unsafe VolumesFrom normalization: " + change)
print("ADMIN_REDUNDANT_VOLUMES_FROM_TESTS=PASS")
PY

export ADMIN_SESSION_SECRET=test-secret
run_line="$(python3 "${SCRIPT_DIR}/admin_container_spec.py" print-run-with-image "${SCRIPT_DIR}/test-fixtures/run-spec-admin.json" "karzar-admin:sha-new")"
echo "$run_line" | grep -q '127.0.0.1:3001:3001' || fail "deploy-new must preserve port binding"
echo "$run_line" | grep -q 'unless-stopped' || fail "deploy-new must preserve restart policy"
echo "$run_line" | grep -q 'karzar-admin:sha-new' || fail "deploy-new must use requested image"
echo "$run_line" | grep -q 'must-not-appear' && fail "secret must not appear in run argv"
pass "deploy-new preserves runtime spec"

cat > "${MOCK_BIN}/wait-staging-http.sh" <<'WAIT'
#!/usr/bin/env bash
echo "$*" >> "${WAIT_LOG}"
if [[ "${MOCK_WAIT_FAIL:-0}" == "1" ]]; then
  if [[ "${MOCK_WAIT_FAIL_ONCE:-0}" == "1" && -n "${WAIT_FAIL_ONCE_FILE:-}" ]]; then
    if [[ -f "${WAIT_FAIL_ONCE_FILE}" ]]; then
      exit 0
    fi
    : >"${WAIT_FAIL_ONCE_FILE}"
    exit 1
  fi
  exit 1
fi
if [[ "${2:-}" != *"/login" ]]; then
  echo "bad url arg" >&2
  exit 1
fi
if [[ "${1:-}" != "admin" ]]; then
  exit 1
fi
exit 0
WAIT
chmod +x "${MOCK_BIN}/wait-staging-http.sh"
export KARZAR_ADMIN_WAIT_HTTP_SCRIPT="${MOCK_BIN}/wait-staging-http.sh"
export WAIT_LOG
karzar_admin_wait_http_readiness "http://127.0.0.1:3001" >/dev/null
grep -q '^admin http://127.0.0.1:3001/login 200$' "$WAIT_LOG" || fail "wait must receive admin label url and 200"
pass "readiness wrapper passes correct wait-staging-http arguments"

# Mock docker for isolation census + rollback verify
export MOCK_DOCKER_FAIL_RUN="${MOCK_DOCKER_FAIL_RUN:-0}"
cat > "${MOCK_BIN}/docker" <<'DOCKER'
#!/usr/bin/env bash
echo "$*" >> "${DOCKER_LOG}"
case "${1:-}" in
  inspect)
    name="${2:-}"
    if [[ "$name" == "karzar_admin" && "${*}" == *"{{.Id}}"* ]]; then echo "id-admin-old"; exit 0; fi
    if [[ "$name" == "karzar_shop" && "${*}" == *"{{.Id}}"* ]]; then echo "id-shop"; exit 0; fi
    if [[ "$name" == "lathe_api" && "${*}" == *"{{.Id}}"* ]]; then echo "id-api"; exit 0; fi
    if [[ "$name" == "lathe_postgres" && "${*}" == *"{{.Id}}"* ]]; then echo "id-pg"; exit 0; fi
    if [[ "$name" == "lathe_redis" && "${*}" == *"{{.Id}}"* ]]; then echo "id-redis"; exit 0; fi
    if [[ "${*}" == *"RestartCount"* ]]; then echo "0"; exit 0; fi
    if [[ "${*}" == *"StartedAt"* ]]; then echo "2026-01-01T00:00:00Z"; exit 0; fi
    if [[ "${*}" == *"State.Status"* ]]; then echo "running"; exit 0; fi
    if [[ "$name" == "karzar_admin" ]]; then
      cat "${FIXTURE_PATH}"
      exit 0
    fi
    echo "[]"
    exit 0
    ;;
  image)
    exit 0
    ;;
  run)
    if [[ "${MOCK_DOCKER_FAIL_RUN:-0}" == "1" && "${*}" == *"karzar-admin:sha-new"* ]]; then
      exit 1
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
export FIXTURE_PATH="$FIXTURE"
export PATH="${MOCK_BIN}:${PATH}"
export DOCKER_LOG

STATE="$(mktemp -d)"
chmod 0700 "$STATE"
karzar_admin_capture_container_census "${STATE}/census.before"
karzar_admin_assert_unrelated_unchanged "${STATE}/census.before" || fail "baseline isolation should pass"
pass "isolation census baseline"

export MOCK_DOCKER_FAIL_RUN=1
export ADMIN_SESSION_SECRET=rollback-test
export GITHUB_SHA=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
export KARZAR_ADMIN_IMAGE="karzar-admin:sha-new"
export KARZAR_ADMIN_DEPLOY_STATE_DIR="$STATE"
export KARZAR_MOCK_REVISION_MAP="karzar-admin:sha-new=${GITHUB_SHA}"
export MODE=deploy

set +e
OUTPUT="$(bash "${SCRIPT_DIR}/deploy-admin-only.sh" 2>&1)"
rc=$?
set -e
echo "$OUTPUT" | grep -q 'ROLLBACK_BEGIN' || fail "failed deploy must attempt rollback"
echo "$OUTPUT" | grep -q 'ROLLBACK_OK\|DEPLOY_RECOVERED_AFTER_ROLLBACK' || fail "rollback must recover"
[[ "$rc" -eq 3 ]] || fail "expected exit 3 after recovered rollback got ${rc}"
grep -qE '\brm\b' "$DOCKER_LOG" || fail "docker rm interactions expected"
[[ "$(grep -cE 'run .*--mount type=bind,source=/opt/karzar/state/home-layout,target=/app/runtime/home-layout' "$DOCKER_LOG")" -eq 2 ]] || fail "new and rollback must both preserve structured writable mount"
pass "automatic rollback on readiness/deploy failure"

# validate-only must not remove admin
: >"$DOCKER_LOG"
export MODE=validate-only
unset ADMIN_SESSION_SECRET
export KARZAR_ADMIN_VALIDATE_STATE_DIR="$STATE/validate"
OUTPUT="$(bash "${SCRIPT_DIR}/deploy-admin-only.sh" 2>&1)" || fail "validate-only should succeed"
echo "$OUTPUT" | grep -q 'validate-only complete' || fail "validate-only message"
grep -q 'docker rm' "$DOCKER_LOG" && fail "validate-only must not docker rm"
grep -q 'docker run' "$DOCKER_LOG" && fail "validate-only must not docker run"
pass "validate-only does not mutate containers"

# Image revision mismatch must abort before any container mutation
: >"$DOCKER_LOG"
export MODE=deploy
export ADMIN_SESSION_SECRET=mismatch-test
export KARZAR_ADMIN_IMAGE="karzar-admin:sha-new"
export GITHUB_SHA=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
export KARZAR_MOCK_REVISION_MAP="karzar-admin:sha-new=cccccccccccccccccccccccccccccccccccccccc"
STATE_MISMATCH="$(mktemp -d)"
chmod 0700 "$STATE_MISMATCH"
export KARZAR_ADMIN_DEPLOY_STATE_DIR="$STATE_MISMATCH"
set +e
OUT_MISMATCH="$(bash "${SCRIPT_DIR}/deploy-admin-only.sh" 2>&1)"
rc_mismatch=$?
set -e
[[ "$rc_mismatch" -eq 1 ]] || fail "image mismatch must exit 1 got ${rc_mismatch}"
echo "$OUT_MISMATCH" | grep -q 'revision=' || fail "mismatch must report revision failure"
grep -qE '(^| )run( |$)' "$DOCKER_LOG" && fail "mismatch must not docker run"
pass "image revision mismatch blocks deploy"

# Successful deploy (mock docker + readiness)
unset MOCK_DOCKER_FAIL_RUN
export MOCK_WAIT_FAIL=0
: >"$DOCKER_LOG"
STATE_OK="$(mktemp -d)"
chmod 0700 "$STATE_OK"
export KARZAR_ADMIN_DEPLOY_STATE_DIR="$STATE_OK"
export KARZAR_MOCK_REVISION_MAP="karzar-admin:sha-new=${GITHUB_SHA}"
set +e
OUT_OK="$(bash "${SCRIPT_DIR}/deploy-admin-only.sh" 2>&1)"
rc_ok=$?
set -e
[[ "$rc_ok" -eq 0 ]] || fail "successful deploy expected 0 got ${rc_ok} output=${OUT_OK}"
echo "$OUT_OK" | grep -q 'admin-only deploy complete' || fail "success marker missing"
grep -qE '(^| )run( |$)' "$DOCKER_LOG" || fail "success path must docker run"
karzar_admin_assert_unrelated_unchanged "${STATE_OK}/containers.census.before" || fail "non-admin containers must stay unchanged"
grep -q 'LIVE_ADMIN_MOUNTS=PASS' <<< "$OUT_OK" || fail "post-switch mount verification missing"
grep -q 'LIVE_ADMIN_HOST_OPTIONS=PASS' <<< "$OUT_OK" || fail "host option parity missing"
pass "successful admin-only deploy preserves isolation"

# Readiness failure after switch triggers rollback
export MOCK_WAIT_FAIL=1
export MOCK_WAIT_FAIL_ONCE=1
export WAIT_FAIL_ONCE_FILE="${MOCK_BIN}/wait.fail.once"
rm -f "${WAIT_FAIL_ONCE_FILE}"
: >"$DOCKER_LOG"
: >"$WAIT_LOG"
STATE_RDY="$(mktemp -d)"
chmod 0700 "$STATE_RDY"
export KARZAR_ADMIN_DEPLOY_STATE_DIR="$STATE_RDY"
set +e
OUT_RDY="$(bash "${SCRIPT_DIR}/deploy-admin-only.sh" 2>&1)"
rc_rdy=$?
set -e
echo "$OUT_RDY" | grep -q 'ROLLBACK_BEGIN reason=readiness_failed' || fail "readiness failure must rollback"
[[ "$rc_rdy" -eq 3 ]] || fail "readiness rollback must exit 3 got ${rc_rdy}"
pass "readiness failure rolls back"

STATE_PERM="$(mktemp -d)"
karzar_admin_secure_state_dir "${STATE_PERM}/nested"
perm="$(stat -c '%a' "${STATE_PERM}/nested")"
[[ "$perm" == "700" ]] || fail "state dir must be mode 0700"
pass "secure state directory permissions"

grep -qE 'docker inspect.*>\s*"' "${SCRIPT_DIR}/deploy-admin-only.sh" \
  && fail "deploy script must not redirect docker inspect to files" || true
pass "deploy script does not write raw inspect dumps"

chmod +x "${SCRIPT_DIR}/deploy-admin-only.sh"
pass "all admin-only behavior tests"
