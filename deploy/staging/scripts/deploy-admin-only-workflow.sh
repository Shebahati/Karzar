#!/usr/bin/env bash
# Manual admin-only workflow adapter. Never sync the live checkout or touch other services.
set -euo pipefail
umask 077
: "${GITHUB_SHA:?}"
: "${GITHUB_RUN_ID:?}"
: "${GITHUB_RUN_ATTEMPT:?}"
: "${MODE:?}"
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ && "$GITHUB_RUN_ID" =~ ^[0-9]+$ && "$GITHUB_RUN_ATTEMPT" =~ ^[0-9]+$ ]]
[[ "$MODE" == runtime-only || "$MODE" == validate-only || "$MODE" == deploy ]]
[[ "$(id -un)" == github-runner ]]
# The self-hosted runner cannot necessarily write /opt/karzar/state.
# Keep rollback records in a persistent private directory outside the checkout
# and runner temporary workspace; never chmod/chown the live server directories.
runner_home="$(getent passwd "$(id -u)" | cut -d: -f6)"
[[ "$runner_home" == /* && -d "$runner_home" && ! -L "$runner_home" && -w "$runner_home" && -x "$runner_home" && "$(stat -c '%u' "$runner_home")" == "$(id -u)" ]] || {
  echo "VERIFY=FAIL runner home unavailable or not owned by runner"; exit 1;
}
state_root="$runner_home/.karzar-admin-deploy-state"
if [[ ! -e "$state_root" && ! -L "$state_root" ]]; then
  mkdir -m 0700 -- "$state_root"
fi
[[ -d "$state_root" && ! -L "$state_root" && -w "$state_root" && -x "$state_root" && "$(stat -c '%u:%a' "$state_root")" == "$(id -u):700" ]] || {
  echo "VERIFY=FAIL private rollback state root unavailable"; exit 1;
}
echo "ROLLBACK_STATE_ROOT=PASS"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export KARZAR_ADMIN_CONTAINER=karzar_admin
export ADMIN_BASE=http://127.0.0.1:3001
export KARZAR_ADMIN_IMAGE="karzar-admin:sha-${GITHUB_SHA}-run-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
export KARZAR_ADMIN_DEPLOY_STATE_DIR="$state_root/admin-only-${GITHUB_SHA}-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
unset KARZAR_MOCK_REVISION_MAP KARZAR_MOCK_SOURCE_MAP KARZAR_ADMIN_WAIT_HTTP_SCRIPT

# Confirm host identity and all existing containers before importing an image.
for name in karzar_admin karzar_shop lathe_api lathe_postgres lathe_redis; do
  [[ "$(docker inspect --format '{{.State.Running}}' "$name")" == true ]]
done
db_sid="$(docker exec lathe_postgres sh -c 'psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d karzar_staging -c "SELECT system_identifier::text FROM pg_control_system()"')"
[[ "$db_sid" == 7664189378775347234 ]] || { echo "VERIFY=FAIL database identity"; exit 1; }
echo "DATABASE_IDENTITY=PASS"

# The established spec adapter only restores simple bind/port/network/env runtime.
# Refuse unsupported configurations BEFORE the production container can be removed.
PYTHONPATH="$SCRIPT_DIR" python3 - <<'PY'
import json, subprocess
from admin_container_spec import _effective_binds, require_home_layout
def stop(reason):
    raise SystemExit("VERIFY=FAIL " + reason)
row = json.loads(subprocess.check_output(["docker", "inspect", "karzar_admin"]))[0]
hc, cfg = row["HostConfig"], row["Config"]
image = json.loads(subprocess.check_output(["docker", "image", "inspect", row["Image"]]))[0]["Config"]
if hc.get("PortBindings") != {"3001/tcp":[{"HostIp":"127.0.0.1","HostPort":"3001"}]}:
    stop("unsupported admin port bindings")
if hc.get("NetworkMode") in ("host", "none") or str(hc.get("NetworkMode","")).startswith("container:"):
    stop("unsupported network")
networks = row.get("NetworkSettings",{}).get("Networks",{})
network_mode = hc.get("NetworkMode") or "default"
if len(networks) != 1 or ("bridge" if network_mode == "default" else network_mode) not in networks:
    stop("network attachment differs from reproducible runtime")
try:
    binds = _effective_binds(row)
    require_home_layout({"host_config": {"binds": binds}, "config": {"env": cfg.get("Env") or []}})
except RuntimeError as exc:
    stop(str(exc))
mounts = row.get("Mounts") or []
print("ADMIN_EFFECTIVE_BINDS=PASS count=" + str(len(binds)))
if cfg.get("Cmd") != image.get("Cmd") or cfg.get("Entrypoint") != image.get("Entrypoint") or cfg.get("User") != image.get("User") or cfg.get("WorkingDir") != image.get("WorkingDir"):
    stop("custom runtime command/user/workdir")
# Emit all unsupported option names in one pass, without dumping Docker inspect
# or arbitrary strings that could contain credentials.
unsupported = []
for key in ("Privileged", "ReadonlyRootfs", "CapAdd", "CapDrop", "Devices",
            "DeviceRequests", "ExtraHosts", "SecurityOpt", "Tmpfs", "Links",
            "VolumesFrom", "Init", "Memory", "NanoCpus", "CpuQuota", "CpusetCpus"):
    value = hc.get(key)
    if value:
        unsupported.append(key)
        detail = str(value) if type(value) in (bool, int) else (
            "count=" + str(len(value)) if isinstance(value, (list, dict)) else "configured"
        )
        print("ADMIN_UNSUPPORTED_HOST_OPTION " + key + "=" + detail, flush=True)
if hc.get("PidsLimit") not in (None, 0, -1):
    unsupported.append("PidsLimit")
    value = hc["PidsLimit"]
    print("ADMIN_UNSUPPORTED_HOST_OPTION PidsLimit=" + (
        str(value) if type(value) is int else "configured"
    ), flush=True)
if (hc.get("RestartPolicy") or {}).get("MaximumRetryCount",0):
    unsupported.append("RestartPolicy.MaximumRetryCount")
    print("ADMIN_UNSUPPORTED_HOST_OPTION RestartPolicy.MaximumRetryCount=configured", flush=True)
env = dict(line.split("=",1) for line in cfg.get("Env",[]) if "=" in line)
secret = env.get("ADMIN_SESSION_SECRET","")
if len(secret) < 32 or any(ord(char) < 32 or ord(char) == 127 for char in secret):
    stop("missing valid live admin session secret")
shared = env.get("HOME_LAYOUT_SHARED_DIR")
if shared and not any(m["Destination"] == shared and m.get("RW") for m in mounts):
    stop("shared home layout writable mount missing")
for key in env:
    if key != "ADMIN_SESSION_SECRET" and any(part in key.upper() for part in ("SECRET","PASSWORD","TOKEN","PRIVATE","KEY")):
        unsupported.append("additional sensitive runtime env (value and name omitted)")
if unsupported:
    stop("unsupported runtime options: " + ", ".join(sorted(set(unsupported))))
print("LIVE_ADMIN_RUNTIME=PASS")
PY

if [[ "$MODE" == runtime-only ]]; then
  echo "ADMIN_RUNTIME_PREFLIGHT=PASS (no image import or container replacement)"
  exit 0
fi
: "${ARTIFACT_DIR:?}"

# Use the exact active secret; never print it or store it in an artifact.
ADMIN_SESSION_SECRET="$(docker inspect karzar_admin | python3 -c 'import json,sys; e=json.load(sys.stdin)[0]["Config"]["Env"]; print(next(v.split("=",1)[1] for v in e if v.startswith("ADMIN_SESSION_SECRET=")),end="")')"
[[ "${#ADMIN_SESSION_SECRET}" -ge 32 ]]
export ADMIN_SESSION_SECRET
# GitHub runner redacts the value in subsequent command output.
if [[ "${GITHUB_ACTIONS:-}" == true ]]; then
  mask="${ADMIN_SESSION_SECRET//%/%25}"
  printf '::add-mask::%s\n' "$mask"
  unset mask
fi

# Image transport is from this run only. Fixed filenames, verified digest and revision.
cd "$ARTIFACT_DIR"
[[ -f admin-image.tar && -f admin-image.sha256 && -f admin-image.id ]]
[[ "$(wc -l < admin-image.sha256)" -eq 1 ]]
read -r digest filename < admin-image.sha256
[[ "$digest" =~ ^[0-9a-f]{64}$ && "$filename" == admin-image.tar ]]
sha256sum -c admin-image.sha256
expected_id="$(cat admin-image.id)"
[[ "$expected_id" =~ ^sha256:[0-9a-f]{64}$ ]]
docker load -i admin-image.tar
[[ "$(docker image inspect --format '{{.Id}}' "$KARZAR_ADMIN_IMAGE")" == "$expected_id" ]]
[[ "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$KARZAR_ADMIN_IMAGE")" == "$GITHUB_SHA" ]]
echo "ADMIN_IMAGE_INTEGRITY=PASS"

# Ensure the old image stays recoverable and no unrelated container changes.
MODE=validate-only bash "$SCRIPT_DIR/deploy-admin-only.sh"
if [[ "$MODE" == validate-only ]]; then
  echo "ADMIN_ONLY_VALIDATION=PASS (no production replacement)"
  exit 0
fi
[[ "${CONFIRMATION:-}" == deploy-admin-only ]]
[[ ! -e "$KARZAR_ADMIN_DEPLOY_STATE_DIR" ]] || { echo "VERIFY=FAIL deploy state directory already exists"; exit 1; }
bash "$SCRIPT_DIR/deploy-admin-only.sh"
[[ "$(docker inspect karzar_admin --format '{{.Image}}')" == "$expected_id" ]]
[[ "$(curl -sS --max-time 15 -o /dev/null -w '%{http_code}' "$ADMIN_BASE/login")" == 200 ]]
echo "ADMIN_ONLY_DEPLOY=PASS revision=$GITHUB_SHA"
