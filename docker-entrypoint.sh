#!/bin/sh
set -e

# Migration policy (see audit/alembic-sev1-reconciliation-20261028/OWNER_RELEASE_PLAN.md):
#   recovery (default) — skip Alembic on boot (live SEV1 recovery).
#   normal — skip Alembic; fail closed if DB head != KARZAR_EXPECTED_ALEMBIC_HEAD.
#   authorized-upgrade — requires RUN_MIGRATIONS=1; upgrade head; verify expected head.
KARZAR_MIGRATION_MODE="${KARZAR_MIGRATION_MODE:-recovery}"
KARZAR_EXPECTED_ALEMBIC_HEAD="${KARZAR_EXPECTED_ALEMBIC_HEAD:-}"

_alembic_current_rev() {
  alembic current 2>/dev/null | awk '/^/ {for (i=1;i<=NF;i++) if ($i ~ /^[a-f0-9]{12}$/) {print $i; exit}}'
}

_schema_mismatch_fatal() {
  current="$1"
  echo "FATAL: schema version mismatch (mode=${KARZAR_MIGRATION_MODE}): current=${current:-unknown} expected=${KARZAR_EXPECTED_ALEMBIC_HEAD}" >&2
  exit 1
}

case "$KARZAR_MIGRATION_MODE" in
  recovery)
    echo "Migration mode recovery: skipping alembic on boot (RUN_MIGRATIONS ignored)."
    ;;
  normal)
    if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
      echo "FATAL: normal mode must not auto-apply migrations (unset RUN_MIGRATIONS)." >&2
      exit 1
    fi
    if [ -n "$KARZAR_EXPECTED_ALEMBIC_HEAD" ]; then
      current="$(_alembic_current_rev)"
      if [ "$current" != "$KARZAR_EXPECTED_ALEMBIC_HEAD" ]; then
        _schema_mismatch_fatal "$current"
      fi
    fi
    echo "Migration mode normal: alembic skipped; schema head verified."
    ;;
  authorized-upgrade)
    if [ "${RUN_MIGRATIONS:-0}" != "1" ]; then
      echo "FATAL: authorized-upgrade requires RUN_MIGRATIONS=1." >&2
      exit 1
    fi
    echo "Applying database migrations (alembic upgrade head)..."
    alembic upgrade head
    if [ -n "$KARZAR_EXPECTED_ALEMBIC_HEAD" ]; then
      current="$(_alembic_current_rev)"
      if [ "$current" != "$KARZAR_EXPECTED_ALEMBIC_HEAD" ]; then
        _schema_mismatch_fatal "$current"
      fi
    fi
    ;;
  *)
    echo "FATAL: unknown KARZAR_MIGRATION_MODE=${KARZAR_MIGRATION_MODE}" >&2
    exit 1
    ;;
esac

APP_SERVER="${APP_SERVER:-uvicorn}"
echo "Starting API server with ${APP_SERVER}..."

if [ "$APP_SERVER" = "gunicorn" ]; then
  exec gunicorn app.main:app -c /app/gunicorn_conf.py
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
