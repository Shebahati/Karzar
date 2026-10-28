# Shared psql helpers for SEV1 rehearsal (optional docker exec when REHEARSAL_PG_CONTAINER is set).
rehearsal_psql() {
  local database="$1"
  shift
  export PGPASSWORD="${TARGET_PGPASSWORD:?}"
  if [[ -n "${REHEARSAL_PG_CONTAINER:-}" ]]; then
    docker exec -e PGPASSWORD="$TARGET_PGPASSWORD" "$REHEARSAL_PG_CONTAINER" \
      psql -U "$TARGET_PGUSER" -d "$database" -v ON_ERROR_STOP=1 "$@"
  else
    psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$database" -v ON_ERROR_STOP=1 "$@"
  fi
}

rehearsal_psql_at() {
  local database="$1"
  local sql="$2"
  rehearsal_psql "$database" -At -c "$sql"
}

rehearsal_psql_stdin() {
  local database="$1"
  export PGPASSWORD="${TARGET_PGPASSWORD:?}"
  if [[ -n "${REHEARSAL_PG_CONTAINER:-}" ]]; then
    docker exec -i -e PGPASSWORD="$TARGET_PGPASSWORD" "$REHEARSAL_PG_CONTAINER" \
      psql -U "$TARGET_PGUSER" -d "$database" -v ON_ERROR_STOP=1 -q
  else
    psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$database" -v ON_ERROR_STOP=1 -q
  fi
}

rehearsal_alembic() {
  local db_name="$1"
  shift
  local root="${REHEARSAL_REPO_ROOT:?set REHEARSAL_REPO_ROOT}"
  export POSTGRES_DB="$db_name"
  if [[ -n "${REHEARSAL_PG_CONTAINER:-}" ]]; then
    local alembic_cmd="python -m alembic"
    for arg in "$@"; do
      alembic_cmd+=" $(printf '%q' "$arg")"
    done
    docker run --rm --network "container:${REHEARSAL_PG_CONTAINER}" \
      -v "$root:/app" \
      -w /app \
      -e POSTGRES_SERVER=127.0.0.1 \
      -e POSTGRES_PORT=5432 \
      -e POSTGRES_USER="$TARGET_PGUSER" \
      -e POSTGRES_PASSWORD="$TARGET_PGPASSWORD" \
      -e POSTGRES_DB="$db_name" \
      -e APP_ENV="${APP_ENV:-development}" \
      -e KARZAR_DATA_PLANE="${KARZAR_DATA_PLANE:-development}" \
      -e SECRET_KEY="${SECRET_KEY:-test-secret-key-with-at-least-32-characters}" \
      -e ADMIN_STEP_UP_PIN="${ADMIN_STEP_UP_PIN:-93827461}" \
      -e DEBUG="${DEBUG:-true}" \
      -e REDIS_HOST="${REDIS_HOST:-127.0.0.1}" \
      -e REDIS_PORT="${REDIS_PORT:-6379}" \
      -e ENABLE_API_DOCS="${ENABLE_API_DOCS:-false}" \
      -e KARZAR_DISABLE_EXTERNAL_INTEGRATIONS="${KARZAR_DISABLE_EXTERNAL_INTEGRATIONS:-1}" \
      -e PYTHONPATH="/app:/opt/site-packages" \
      -v "${REHEARSAL_PYTHON_SITE_PACKAGES:-/home/shebahati/Projects/Karzar/.venv/lib/python3.12/site-packages}:/opt/site-packages:ro" \
      python:3.12-bookworm \
      bash -lc "
        set -euo pipefail
        ${alembic_cmd}
      "
  else
    (
      cd "$root"
      alembic "$@"
    )
  fi
}
