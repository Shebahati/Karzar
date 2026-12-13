#!/usr/bin/env bash
# Build an immutable candidate and rehearse ONLY on synthetic, isolated services.
set -euo pipefail

fail() { echo "RBAC_REHEARSAL=BLOCKED $1"; exit 1; }
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == self-hosted &&
   "${GITHUB_EVENT_NAME:-}" == workflow_dispatch &&
   "${GITHUB_REPOSITORY:-}" == Shebahati/Karzar &&
   "${GITHUB_REF:-}" == refs/heads/main &&
   "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ &&
   "${EXPECTED_SHA:-}" == "$GITHUB_SHA" &&
   "${GITHUB_RUN_ID:-}" =~ ^[0-9]+$ && "${GITHUB_RUN_ATTEMPT:-}" =~ ^[0-9]+$ &&
   "$(id -un)" == github-runner ]] || fail runner_guard
[[ "${EXPECTED_OLD_IMAGE:-}" =~ ^sha256:[0-9a-f]{64}$ ]] || fail image_input
[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]] || fail checkout_identity
[[ "$(docker inspect --type container --format '{{.Image}}' lathe_api)" == "$EXPECTED_OLD_IMAGE" ]] || fail live_api_image_changed
old_id="$EXPECTED_OLD_IMAGE"
pg_id="$(docker inspect --type container --format '{{.Image}}' lathe_postgres)"
redis_id="$(docker inspect --type container --format '{{.Image}}' lathe_redis)"
[[ "$pg_id" =~ ^sha256:[0-9a-f]{64}$ && "$redis_id" =~ ^sha256:[0-9a-f]{64}$ ]] || fail dependency_identity

# Read only three whitelisted boot options; do not print raw live env.
boot_config="$(docker inspect --type container lathe_api | python3 -c '
import json, sys
e = dict(s.split("=", 1) for s in json.load(sys.stdin)[0]["Config"]["Env"] if "=" in s)
mode = e.get("KARZAR_MIGRATION_MODE", "recovery")
head = e.get("KARZAR_EXPECTED_ALEMBIC_HEAD", "")
migration = e.get("RUN_MIGRATIONS", "0")
if mode not in ("normal", "recovery") or migration not in ("0", "false", "False", ""):
    raise SystemExit(1)
if mode == "normal" and head != "f03dec26img1":
    raise SystemExit(1)
print(mode)
')" || fail live_boot_policy
echo "OLD_BOOT_MODE=$boot_config"

docker_root="$(docker info --format '{{.DockerRootDir}}')"
[[ "$docker_root" == /* ]] || fail docker_root
free_kib() { df -Pk "$docker_root" | awk 'END {print $4}'; }
[[ "$(free_kib)" -ge $((16 * 1024 * 1024)) ]] || fail disk_before_build
awk '/^MemAvailable:/ {ok=($2 >= 3*1024*1024)} END {exit !ok}' /proc/meminfo || fail memory_before_build

prefix="karzar_rbac_reh_${GITHUB_RUN_ID}_${GITHUB_RUN_ATTEMPT}"
label="com.karzar.rbac-rehearsal=$prefix"
network="$prefix-net"
pg="$prefix-pg"
redis="$prefix-redis"
old_api="$prefix-old"
new_api="$prefix-new"
migration="$prefix-migrate"
tag="karzar-app:rbac-rehearsal-${GITHUB_SHA}-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
for name in "$pg" "$redis" "$old_api" "$new_api" "$migration"; do
  if docker container inspect "$name" >/dev/null 2>&1; then fail existing_test_container; fi
done
if docker network inspect "$network" >/dev/null 2>&1; then fail existing_test_network; fi
if docker image inspect "$tag" >/dev/null 2>&1; then fail existing_candidate_tag; fi

work="$(mktemp -d "${RUNNER_TEMP:?}/rbac-release.XXXXXX")"
retain=0
remove_owned() {
  local name="$1" owner
  owner="$(docker container inspect --format '{{index .Config.Labels "com.karzar.rbac-rehearsal"}}' "$name" 2>/dev/null)" || return 0
  [[ "$owner" == "$prefix" ]] || { echo "CLEANUP_REFUSED_FOREIGN_CONTAINER=$name"; return 1; }
  docker rm -f -v "$name" >/dev/null
}
cleanup() {
  local exit_status=$?
  trap - EXIT
  for name in "$migration" "$new_api" "$old_api" "$redis" "$pg"; do
    remove_owned "$name" || exit_status=1
  done
  if [[ "$(docker network inspect --format '{{index .Labels "com.karzar.rbac-rehearsal"}}' "$network" 2>/dev/null || true)" == "$prefix" ]]; then
    docker network rm "$network" >/dev/null || exit_status=1
  fi
  if [[ "$retain" != 1 && "$(docker image inspect --format '{{index .Config.Labels "com.karzar.rbac-rehearsal"}}' "$tag" 2>/dev/null || true)" == "$prefix" ]]; then
    docker image rm "$tag" >/dev/null || exit_status=1
  fi
  rm -rf -- "$work"
  exit "$exit_status"
}
trap cleanup EXIT
# Fresh, tracked source only, then use established backend context exclusions.
mkdir -p "$work/tree"
git archive "$GITHUB_SHA" | tar -x -C "$work/tree"
bash "$work/tree/scripts/ops/build_staging_backend_deploy_context.sh" "$work/context"
docker build --label "$label" --label "org.opencontainers.image.revision=$GITHUB_SHA" \
  -f "$work/context/deploy/staging/Dockerfile.staging" -t "$tag" "$work/context"
candidate="$(docker image inspect --format '{{.Id}}' "$tag")"
[[ "$candidate" =~ ^sha256:[0-9a-f]{64}$ && "$candidate" != "$old_id" ]] || fail candidate_identity
[[ "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$candidate")" == "$GITHUB_SHA" ]] || fail revision_label
echo "CANDIDATE_IMAGE_ID=$candidate"
echo "CANDIDATE_REVISION=$GITHUB_SHA"
[[ "$(free_kib)" -ge $((8 * 1024 * 1024)) ]] || fail disk_after_build

# No published ports, live networks, live mounts, secrets, or production data.
docker network create --internal --label "$label" "$network" >/dev/null
[[ "$(docker network inspect --format '{{.Internal}}' "$network")" == true ]] || fail network_not_internal
docker run -d --name "$pg" --label "$label" --network "$network" --network-alias pg \
  --memory 768m --cpus 1 -e POSTGRES_USER=rbac_rehearsal -e POSTGRES_PASSWORD=rbac_disposable \
  -e POSTGRES_DB=karzar_rbac_rehearsal "$pg_id" >/dev/null
docker run -d --name "$redis" --label "$label" --network "$network" --network-alias redis \
  --memory 192m --cpus 1 "$redis_id" >/dev/null
for i in $(seq 1 60); do
  if docker exec "$pg" pg_isready -U rbac_rehearsal -d karzar_rbac_rehearsal >/dev/null 2>&1 &&
     docker exec "$redis" redis-cli ping 2>/dev/null | grep -qx PONG; then break; fi
  sleep 2
done
docker exec "$pg" pg_isready -U rbac_rehearsal -d karzar_rbac_rehearsal >/dev/null || fail isolated_db_not_ready

sql() {
  docker exec "$pg" psql -X -qAt -v ON_ERROR_STOP=1 -U rbac_rehearsal -d karzar_rbac_rehearsal -c "$1"
}
sid="$(sql 'SELECT system_identifier::text FROM pg_control_system()')"
[[ "$sid" =~ ^[0-9]+$ && "$sid" != 7664189378775347234 &&
   "$(sql 'SELECT current_database()')" == karzar_rbac_rehearsal ]] || fail disposable_identity
echo "DISPOSABLE_DATABASE_IDENTITY=PASS"

env_args=(
  -e APP_ENV=development -e DEBUG=true -e KARZAR_DATA_PLANE=development
  -e KARZAR_MEDIA_PLANE=development -e POSTGRES_USER=rbac_rehearsal
  -e POSTGRES_PASSWORD=rbac_disposable -e POSTGRES_DB=karzar_rbac_rehearsal
  -e POSTGRES_SERVER=pg -e POSTGRES_PORT=5432 -e REDIS_HOST=redis -e REDIS_PORT=6379
  -e SECRET_KEY=rbac-rehearsal-only-synthetic-key-2026
  -e ADMIN_STEP_UP_PIN=93827461 -e ENABLE_API_DOCS=false -e LOG_TO_FILE=false
  -e SMS_PROVIDER=console -e OTP_DEV_ECHO=false -e PAYMENT_PROVIDER=mock
  -e PURCHASE_CHECKOUT_ENABLED=false -e HESABFA_ENABLED=false -e HESABFA_ADMIN_READS_ENABLED=false
  -e POSTEX_ENABLED=false -e DISABLE_BACKGROUND_WORKERS=1 -e CATALOG_MANAGER_ENABLED=false
  -e RUN_MIGRATIONS=0 -e APP_SERVER=uvicorn
)
migrate() {
  docker run --rm --name "$migration" --label "$label" --network "$network" \
    --memory 768m --cpus 1 "${env_args[@]}" --entrypoint alembic "$candidate" upgrade "$1"
}
boot() {
  local name="$1" image="$2" mode="$3" head="$4"
  docker run -d --name "$name" --label "$label" --network "$network" \
    --memory 768m --cpus 1 "${env_args[@]}" \
    -e "KARZAR_MIGRATION_MODE=$mode" -e "KARZAR_EXPECTED_ALEMBIC_HEAD=$head" "$image" >/dev/null
}
smoke() {
  local name="$1"
  for i in $(seq 1 60); do
    if docker exec "$name" curl -fsS --max-time 5 http://127.0.0.1:8000/ready >/dev/null 2>&1; then
      docker exec "$name" curl -fsS --max-time 10 'http://127.0.0.1:8000/api/v1/products/?limit=1' >/dev/null &&
      docker exec "$name" curl -fsS --max-time 10 http://127.0.0.1:8000/api/v1/commerce/purchase-status >/dev/null || return 1
      smoke_identities "$name"
      return $?
    fi
    if [[ "$(docker inspect --format '{{.State.Running}}' "$name")" != true ]]; then break; fi
    sleep 2
  done
  # These containers have synthetic env and no production data.
  docker logs --tail 60 "$name" 2>&1 || true
  return 1
}
# Persist synthetic existing-role accounts before upgrading, then verify that
# the identical identities still authenticate on both images after migration.
seed_existing_roles() {
  docker run --rm -i --name "$migration" --label "$label" --network "$network" \
    --memory 768m --cpus 1 "${env_args[@]}" --entrypoint python "$candidate" - <<'PY_SEED'
import asyncio
from sqlalchemy import func, select, text
from app.core.config import settings
from app.core.security import get_password_hash
from app.db.database import async_session_maker, engine
from app.db.models import User, UserRole

async def seed():
    if (settings.POSTGRES_DB != "karzar_rbac_rehearsal" or
            settings.POSTGRES_SERVER != "pg" or
            settings.KARZAR_DATA_PLANE != "development" or
            settings.CATALOG_MANAGER_ENABLED):
        raise RuntimeError("Unexpected synthetic DB target")
    try:
        async with async_session_maker() as db:
            if await db.scalar(text("SELECT current_database()")) != "karzar_rbac_rehearsal":
                raise RuntimeError("Wrong DB")
            if await db.scalar(select(func.count(User.id))):
                raise RuntimeError("Refusing nonempty users table")
            for phone, role in (("09127773491", UserRole.SUPER_ADMIN),
                                ("09127773492", UserRole.B2C_CUSTOMER)):
                db.add(User(phone_number=phone, role=role, is_active=True,
                            full_name="Synthetic rehearsal", hashed_password=get_password_hash("RBAC-test-only-123!")))
            await db.commit()
    finally:
        await engine.dispose()

asyncio.run(seed())
PY_SEED
}

smoke_identities() {
  docker exec -i "$1" python - <<'PY_LOGIN'
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

api = "http://127.0.0.1:8000/api/v1"
for phone, expected in (("09127773491", "super_admin"), ("09127773492", "b2c_customer")):
    body = urlencode({"username": phone, "password": "RBAC-test-only-123!"}).encode()
    with urlopen(Request(api + "/auth/login", data=body), timeout=10) as result:
        token = json.load(result)["access_token"]
    with urlopen(Request(api + "/auth/me", headers={"Authorization": "Bearer " + token}), timeout=10) as result:
        identity = json.load(result)
    if identity.get("role") != expected or identity.get("is_active") is not True:
        raise RuntimeError("Existing synthetic identity no longer authenticates")
print("EXISTING_ROLES_SMOKE=PASS")
PY_LOGIN
}

enum_sql="SELECT EXISTS (SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid WHERE t.typname='userrole' AND e.enumlabel='catalog_manager')"

migrate f03dec26img1
[[ "$(sql 'SELECT version_num FROM alembic_version')" == f03dec26img1 && "$(sql "$enum_sql")" == f ]] || fail baseline_schema
echo "PREDECESSOR_SCHEMA=PASS"
seed_existing_roles
boot "$old_api" "$old_id" "$boot_config" f03dec26img1
smoke "$old_api" || fail old_baseline_smoke
echo "OLD_IMAGE_BEFORE_MIGRATION=PASS"
remove_owned "$old_api"

migrate rbac02role01
[[ "$(sql 'SELECT version_num FROM alembic_version')" == rbac02role01 && "$(sql "$enum_sql")" == t ]] || fail target_schema
echo "ROLE_MIGRATION=PASS"
boot "$new_api" "$candidate" normal rbac02role01
smoke "$new_api" || fail new_image_smoke
echo "CANDIDATE_ROLE_OFF_SMOKE=PASS"
remove_owned "$new_api"

# Test the old image with the actual prior mode and head. Never switch modes
# just to obtain a green rollback result; never downgrade the database.
boot "$old_api" "$old_id" "$boot_config" f03dec26img1
smoke "$old_api" || fail old_image_not_compatible_after_migration
echo "OLD_IMAGE_EXPANDED_SCHEMA_PRE_PROVISIONING_SMOKE=PASS"
remove_owned "$old_api"

[[ "$(docker inspect --type container --format '{{.Image}}' lathe_api)" == "$old_id" ]] || fail live_image_changed
echo "LIVE_API_IMAGE_UNCHANGED=PASS"
retain=1
echo "CANDIDATE_RETAINED_TAG=$tag"
echo "ROLLBACK_SCOPE=SYNTHETIC_EXISTING_ROLES_BEFORE_STAFF_PROVISIONING_ONLY"
echo "OFFSITE_RESTORE=NOT_TESTED"
echo "PRODUCTION_AUTHORIZATION=NOT_GRANTED"
echo "RBAC_REHEARSAL=PASS"
