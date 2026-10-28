#!/bin/sh
set -e

# Fail-closed: live recovery may override entrypoint to skip migrations.
# Authorize schema apply only when RUN_MIGRATIONS=1 (owner release window).
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations (alembic upgrade head)..."
  alembic upgrade head
else
  echo "Skipping alembic (set RUN_MIGRATIONS=1 to apply pending revisions)."
fi

APP_SERVER="${APP_SERVER:-uvicorn}"
echo "Starting API server with ${APP_SERVER}..."

if [ "$APP_SERVER" = "gunicorn" ]; then
  exec gunicorn app.main:app -c /app/gunicorn_conf.py
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
