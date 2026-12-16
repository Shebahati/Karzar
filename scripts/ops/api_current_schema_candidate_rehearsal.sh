#!/usr/bin/env bash
# No live migration or deployment. Rehearse current schema and role flag using isolated services.
set -euo pipefail

fail() { echo "API_CURRENT_SCHEMA_REHEARSAL=BLOCKED $1"; exit 1; }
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

# Read only four whitelisted boot options; do not print raw live env.
boot_config="$(docker inspect --type container lathe_api | python3 -c '
import json, sys
e = dict(s.split("=", 1) for s in json.load(sys.stdin)[0]["Config"]["Env"] if "=" in s)
mode = e.get("KARZAR_MIGRATION_MODE", "recovery")
head = e.get("KARZAR_EXPECTED_ALEMBIC_HEAD", "")
migration = e.get("RUN_MIGRATIONS", "")
if mode != "normal" or migration != "0" or head != "rbac02role01" or e.get("CATALOG_MANAGER_ENABLED") != "true":
    raise SystemExit(1)
print(mode)
')" || fail live_boot_policy
echo "LIVE_BOOT_POLICY=PASS mode=$boot_config head=rbac02role01 flag=true migrations=0"
# Verify the existing DB head with a read-only transaction; do not dump credentials.
live_head="$(docker exec lathe_postgres sh -c 'psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "BEGIN READ ONLY; SELECT version_num FROM alembic_version; ROLLBACK;"')"
[[ "$live_head" == rbac02role01 ]] || fail unexpected_live_schema
live_ids="$(docker inspect --format '{{.Name}} {{.Id}} {{.Image}}' lathe_api lathe_postgres lathe_redis karzar_shop karzar_admin)"

docker_root="$(docker info --format '{{.DockerRootDir}}')"
[[ "$docker_root" == /* ]] || fail docker_root
free_kib() { df -Pk "$docker_root" | awk 'END {print $4}'; }
[[ "$(free_kib)" -ge $((16 * 1024 * 1024)) ]] || fail disk_before_build
awk '/^MemAvailable:/ {ok=($2 >= 3*1024*1024)} END {exit !ok}' /proc/meminfo || fail memory_before_build

prefix="karzar_api_reh_${GITHUB_RUN_ID}_${GITHUB_RUN_ATTEMPT}"
label="com.karzar.api-rehearsal=$prefix"
network="$prefix-net"
pg="$prefix-pg"
redis="$prefix-redis"
old_api="$prefix-old"
new_api="$prefix-new"
migration="$prefix-migrate"
tag="karzar-app:api-rehearsal-${GITHUB_SHA}-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
for name in "$pg" "$redis" "$old_api" "$new_api" "$migration"; do
  if docker container inspect "$name" >/dev/null 2>&1; then fail existing_test_container; fi
done
if docker network inspect "$network" >/dev/null 2>&1; then fail existing_test_network; fi
if docker image inspect "$tag" >/dev/null 2>&1; then fail existing_candidate_tag; fi

work="$(mktemp -d "${RUNNER_TEMP:?}/api-release.XXXXXX")"
retain=0
remove_owned() {
  local name="$1" owner
  owner="$(docker container inspect --format '{{index .Config.Labels "com.karzar.api-rehearsal"}}' "$name" 2>/dev/null)" || return 0
  [[ "$owner" == "$prefix" ]] || { echo "CLEANUP_REFUSED_FOREIGN_CONTAINER=$name"; return 1; }
  docker rm -f -v "$name" >/dev/null
}
cleanup() {
  local exit_status=$?
  trap - EXIT
  for name in "$migration" "$new_api" "$old_api" "$redis" "$pg"; do
    remove_owned "$name" || exit_status=1
  done
  if [[ "$(docker network inspect --format '{{index .Labels "com.karzar.api-rehearsal"}}' "$network" 2>/dev/null || true)" == "$prefix" ]]; then
    docker network rm "$network" >/dev/null || exit_status=1
  fi
  if [[ "$retain" != 1 && "$(docker image inspect --format '{{index .Config.Labels "com.karzar.api-rehearsal"}}' "$tag" 2>/dev/null || true)" == "$prefix" ]]; then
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
# The official Postgres entrypoint briefly starts a Unix-socket-only server
# for initialization, then stops it before starting the permanent server.
# A socket pg_isready can report ready during that temporary server.
sql() {
  docker exec -e PGPASSWORD=rbac_disposable -e PGCONNECT_TIMEOUT=3 "$pg" \
    psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U rbac_rehearsal -d karzar_rbac_rehearsal -c "$1"
}
stable=0
for i in $(seq 1 60); do
  if [[ "$(sql 'SELECT current_database()' 2>/dev/null)" == karzar_rbac_rehearsal ]] &&
     docker exec "$redis" redis-cli ping 2>/dev/null | grep -qx PONG; then
    stable=$((stable + 1))
    if [[ "$stable" -ge 2 ]]; then break; fi
  else
    stable=0
  fi
  if [[ "$(docker inspect --format '{{.State.Running}}' "$pg")" != true ||
        "$(docker inspect --format '{{.State.Running}}' "$redis")" != true ]]; then
    break
  fi
  sleep 2
done
if [[ "$stable" -lt 2 ]] ||
   [[ "$(sql 'SELECT current_database()' 2>/dev/null)" != karzar_rbac_rehearsal ]] ||
   ! docker exec "$redis" redis-cli ping 2>/dev/null | grep -qx PONG; then
  # Only owned disposable containers have been created here; no live logs.
  docker logs --tail 60 "$pg" 2>&1 || true
  docker logs --tail 30 "$redis" 2>&1 || true
  fail isolated_db_not_ready
fi
echo "ISOLATED_SERVICES_TCP_READY=PASS"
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
  -e POSTEX_ENABLED=false -e DISABLE_BACKGROUND_WORKERS=1 -e CATALOG_MANAGER_ENABLED=true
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
# Seed synthetic accounts on the already-current isolated schema.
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
            not settings.CATALOG_MANAGER_ENABLED):
        raise RuntimeError("Unexpected synthetic DB target")
    try:
        async with async_session_maker() as db:
            if await db.scalar(text("SELECT current_database()")) != "karzar_rbac_rehearsal":
                raise RuntimeError("Wrong DB")
            if await db.scalar(select(func.count(User.id))):
                raise RuntimeError("Refusing nonempty users table")
            for phone, role in (("09127773491", UserRole.SUPER_ADMIN),
                                ("09127773492", UserRole.B2C_CUSTOMER),
                                ("09127773493", UserRole("catalog_manager"))):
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
for phone, expected in (("09127773491", "super_admin"), ("09127773492", "b2c_customer"), ("09127773493", "catalog_manager")):
    body = urlencode({"username": phone, "password": "RBAC-test-only-123!"}).encode()
    with urlopen(Request(api + "/auth/login", data=body), timeout=10) as result:
        token = json.load(result)["access_token"]
    with urlopen(Request(api + "/auth/me", headers={"Authorization": "Bearer " + token}), timeout=10) as result:
        identity = json.load(result)
    if identity.get("role") != expected or identity.get("is_active") is not True:
        raise RuntimeError("Existing synthetic identity no longer authenticates")
print("CURRENT_ROLES_SMOKE=PASS")
PY_LOGIN
}

enum_sql="SELECT EXISTS (SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid WHERE t.typname='userrole' AND e.enumlabel='catalog_manager')"

# Only the disposable PostgreSQL receives migrations. Production stays untouched.
migrate rbac02role01
[[ "$(sql 'SELECT version_num FROM alembic_version')" == rbac02role01 && "$(sql "$enum_sql")" == t ]] || fail isolated_target_schema
echo "CURRENT_SCHEMA=PASS"
seed_existing_roles
boot "$old_api" "$old_id" normal rbac02role01
smoke "$old_api" || fail old_current_schema_smoke
echo "OLD_IMAGE_CURRENT_SCHEMA=PASS"
remove_owned "$old_api"
boot "$new_api" "$candidate" normal rbac02role01
smoke "$new_api" || fail candidate_current_schema_smoke
echo "CANDIDATE_CURRENT_SCHEMA=PASS"
remove_owned "$new_api"
boot "$old_api" "$old_id" normal rbac02role01
smoke "$old_api" || fail rollback_smoke
echo "ROLLBACK_CURRENT_SCHEMA=PASS"
remove_owned "$old_api"
[[ "$(docker inspect --format '{{.Name}} {{.Id}} {{.Image}}' lathe_api lathe_postgres lathe_redis karzar_shop karzar_admin)" == "$live_ids" ]] || fail live_container_changed
echo "LIVE_CONTAINERS_UNCHANGED=PASS"
retain=1
echo "CANDIDATE_RETAINED_TAG=$tag"
echo "ROLLBACK_SCOPE=SYNTHETIC_CURRENT_SCHEMA_ONLY"
echo "PRODUCTION_AUTHORIZATION=NOT_GRANTED"
echo "API_CURRENT_SCHEMA_REHEARSAL=PASS"
