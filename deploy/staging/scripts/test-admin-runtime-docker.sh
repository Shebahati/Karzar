#!/usr/bin/env bash
# Real Docker rehearsal in disposable GitHub-hosted CI, never on a live VPS.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]] || {
  echo "This integration test requires a GitHub-hosted runner"; exit 1;
}
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tmp="$(mktemp -d)"
image="karzar-admin-runtime-ci:${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
created=""
source_id=""
inherited_id=""
cleanup() {
  if [[ -n "$inherited_id" ]]; then docker rm -v "$inherited_id" >/dev/null 2>&1 || true; fi
  if [[ -n "$created" ]]; then docker rm -f "$created" >/dev/null 2>&1 || true; fi
  if [[ -n "$source_id" ]]; then docker rm -v "$source_id" >/dev/null 2>&1 || true; fi
  docker image rm "$image" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir "$tmp/bind"
cat > "$tmp/Dockerfile" <<'DOCKER'
FROM busybox:1.36.1
CMD ["sleep", "300"]
DOCKER
docker build -q -t "$image" "$tmp"
if docker inspect karzar_admin >/dev/null 2>&1; then
  echo "Unexpected admin container exists; refusing test"; exit 1
fi
export ADMIN_SESSION_SECRET=synthetic-ci-test-secret-not-production
# An inheritance declaration with no extra effective mount is redundant.
source_id="$(docker create "$image")"
created="$(docker run -d --name karzar_admin --restart unless-stopped \
  -p 127.0.0.1:3001:3001 --init --memory 128m --cpus 0.5 \
  --pids-limit 128 --cap-drop ALL --security-opt no-new-privileges \
  --volumes-from "$source_id" \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  --mount "type=bind,source=$tmp/bind,target=/app/runtime/test" \
  -e ADMIN_SESSION_SECRET "$image")"
[[ "$(docker inspect karzar_admin --format '{{len .HostConfig.VolumesFrom}}')" == 1 ]]
spec="$tmp/spec/run-spec.json"
python3 "$SCRIPT_DIR/admin_container_spec.py" capture karzar_admin "$spec"
python3 "$SCRIPT_DIR/admin_container_spec.py" validate-deploy "$spec"
python3 "$SCRIPT_DIR/admin_container_spec.py" rehearse-create "$spec" "$image" \
  "karzar_admin_rehearsal_${GITHUB_RUN_ID}_${GITHUB_RUN_ATTEMPT}_old"
[[ "$(docker inspect karzar_admin --format '{{.Id}}')" == "$created" ]]
[[ "$(docker inspect karzar_admin --format '{{.State.Running}}')" == true ]]
if docker inspect "karzar_admin_rehearsal_${GITHUB_RUN_ID}_${GITHUB_RUN_ATTEMPT}_old" >/dev/null 2>&1; then
  echo "Rehearsal candidate was not removed"; exit 1
fi
# Inheritance that contributes a unique mount is not safe to flatten.
inherited_id="$(docker create --volumes-from "$created" "$image")"
PYTHONPATH="$SCRIPT_DIR" python3 - "$inherited_id" <<'PY'
import json, subprocess, sys
from admin_container_spec import _redundant_volumes_from
row = json.loads(subprocess.check_output(["docker", "inspect", sys.argv[1]]))[0]
assert row["HostConfig"]["VolumesFrom"]
assert row["Mounts"]
try:
    _redundant_volumes_from(row)
except RuntimeError:
    print("ADMIN_UNIQUE_INHERITED_MOUNT_BLOCKED=PASS")
else:
    raise AssertionError("unique inherited mount incorrectly accepted")
PY
echo "ADMIN_REAL_DOCKER_RUNTIME_REHEARSAL=PASS"
