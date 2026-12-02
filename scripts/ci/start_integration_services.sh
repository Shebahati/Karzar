#!/usr/bin/env bash
# Start Postgres + Redis for backend CI heavy tests (no GHA job-level services on R0/R1).
set -euo pipefail
# Opt-in only on disposable GitHub-hosted CI; normal volume remains the default.
pg_storage=()
case "${KARZAR_CI_PG_TMPFS:-0}" in
  0) ;;
  1)
    if [[ ${GITHUB_ACTIONS:-} != true || ${RUNNER_ENVIRONMENT:-} != github-hosted ]]; then
      echo "Refusing CI tmpfs outside GitHub-hosted Actions" >&2
      exit 1
    fi
    awk '/^MemAvailable:/ {ok=($2 >= 5*1024*1024)} END {exit !ok}' /proc/meminfo || {
      echo "Insufficient available memory for CI tmpfs (5 GiB required)" >&2
      exit 1
    }
    pg_storage=(--tmpfs /var/lib/postgresql/data:rw,size=2147483648)
    ;;
  *) echo "Invalid KARZAR_CI_PG_TMPFS value" >&2; exit 1 ;;
esac
docker rm -f ci-postgres ci-redis >/dev/null 2>&1 || true
docker run -d --name ci-postgres \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=karzar_ci \
  -p 5432:5432 \
  "${pg_storage[@]}" \
  postgres:15
docker run -d --name ci-redis -p 6379:6379 redis:7
for i in $(seq 1 30); do
  if docker exec ci-postgres pg_isready -U postgres >/dev/null 2>&1 && docker exec ci-redis redis-cli ping | grep -q PONG; then
    docker exec ci-postgres psql -U postgres -d postgres -v ON_ERROR_STOP=1 -c "
CREATE TABLE IF NOT EXISTS karzar_disposable_pg_guard (
  purpose text PRIMARY KEY,
  sentinel text NOT NULL,
  provisioned_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO karzar_disposable_pg_guard (purpose, sentinel)
VALUES ('brand_bulk_pricing_concurrency', 'karzar-ci-disposable-pg-v1')
ON CONFLICT (purpose) DO UPDATE SET sentinel = EXCLUDED.sentinel, provisioned_at = now();
"
    if [[ ${KARZAR_CI_PG_TMPFS:-0} == 1 ]]; then
      mount_options=$(docker inspect --format '{{ index .HostConfig.Tmpfs "/var/lib/postgresql/data" }}' ci-postgres)
      [[ "$mount_options" == 'rw,size=2147483648' ]] || {
        echo "CI tmpfs mount verification failed" >&2; exit 1;
      }
      docker exec ci-postgres awk '$2=="/var/lib/postgresql/data" && $3=="tmpfs" {ok=1} END {exit !ok}' /proc/mounts
      durability=$(docker exec ci-postgres psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 -c "SELECT current_setting('fsync'), current_setting('synchronous_commit'), current_setting('full_page_writes');")
      [[ "$durability" == 'on|on|on' ]] || { echo "Unexpected durability settings" >&2; exit 1; }
      echo "CI_PG_STORAGE=tmpfs SIZE_LIMIT=2147483648 DURABILITY_SETTINGS=$durability"
    else
      echo "CI_PG_STORAGE=default_volume"
    fi
    echo "Integration services ready"
    exit 0
  fi
  sleep 2
done
echo "Timed out waiting for Postgres/Redis" >&2
exit 1
