#!/bin/sh
set -e

APP_ROOT="$(cd "$(dirname "$0")" && pwd)"

python3 "${APP_ROOT}/scripts/ops/karzar_alembic_revision_inspect.py" migration-gate \
  --mode "${KARZAR_MIGRATION_MODE:-recovery}" \
  --expected "${KARZAR_EXPECTED_ALEMBIC_HEAD:-}" \
  --run-migrations "${RUN_MIGRATIONS:-0}" || exit 1

APP_SERVER="${APP_SERVER:-uvicorn}"
echo "Starting API server with ${APP_SERVER}..."

if [ "$APP_SERVER" = "gunicorn" ]; then
  exec gunicorn app.main:app -c /app/gunicorn_conf.py
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
