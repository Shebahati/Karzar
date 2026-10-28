#!/usr/bin/env bash
# Disposable restore rehearsal for Alembic SEV1 — fail-closed isolation + post-checks.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  REHEARSAL_DEDICATED_PG=1 \
  REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER=<non-live pg_control_system id> \
  REHEARSAL_ATTESTED_DATA_DIRECTORY=<SHOW data_directory on disposable instance> \
  REHEARSAL_ATTESTED_INSTANCE_ID=<operator label for disposable PG instance> \
  BACKUP_SQL_GZ=/path/to/karzar_*.sql.gz \
  TARGET_PGHOST=127.0.0.1 TARGET_PGPORT=5439 \
  TARGET_PGUSER=postgres TARGET_PGPASSWORD=... \
  bash scripts/ops/alembic_sev1_disposable_rehearsal.sh

Optional:
  REHEARSAL_PG_CONTAINER=<docker container name for audit trail>

Never targets live cluster system_identifier 7664189378775347234.
Creates karzar_sev1_reh_* only on attested disposable Postgres; drops DB on exit.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
EVIDENCE="$ROOT/audit/alembic-sev1-reconciliation-20261028/DISPOSABLE_REHEARSAL_RESULT.json"
export REHEARSAL_EVIDENCE_PATH="$EVIDENCE"
REHEARSE_DB=""
REHEARSAL_SUCCEEDED=0
REHEARSAL_CLEANUP_ERROR=""
ISOLATION_PROOF_JSON=""

fail_and_exit() {
  local stage="$1"
  local reason="$2"
  local code="${3:-2}"
  export REHEARSAL_FAIL_STAGE="$stage"
  export REHEARSAL_FAIL_REASON="$reason"
  export REHEARSAL_CLEANUP_ERROR="$REHEARSAL_CLEANUP_ERROR"
  export REHEARSAL_ISOLATION_PROOF_JSON="$ISOLATION_PROOF_JSON"
  python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_evidence.py" fail >&2 || true
  exit "$code"
}

cleanup_db() {
  if [[ -z "${REHEARSE_DB:-}" ]]; then
    return 0
  fi
  export PGPASSWORD="${TARGET_PGPASSWORD:?}"
  local drop_err=""
  if ! drop_err="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"${REHEARSE_DB}\" WITH (FORCE);" 2>&1)"; then
    REHEARSAL_CLEANUP_ERROR="drop_database_failed:${drop_err}"
    echo "FATAL: rehearsal cleanup failed for database ${REHEARSE_DB}: ${drop_err}" >&2
    return 1
  fi
  return 0
}

on_exit() {
  local exit_code=$?
  if [[ -n "${REHEARSE_DB:-}" ]]; then
    if ! cleanup_db; then
      export REHEARSAL_CLEANUP_ERROR
      export REHEARSAL_ISOLATION_PROOF_JSON="$ISOLATION_PROOF_JSON"
      if [[ "$REHEARSAL_SUCCEEDED" == "1" ]]; then
        export REHEARSAL_FAIL_STAGE=cleanup
        export REHEARSAL_FAIL_REASON=verify_passed_cleanup_failed
        python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_evidence.py" fail >&2 || true
        exit_code=8
      elif [[ -z "${REHEARSAL_FAIL_STAGE:-}" ]]; then
        export REHEARSAL_FAIL_STAGE=cleanup
        export REHEARSAL_FAIL_REASON="${REHEARSAL_FAIL_REASON:-rehearsal_failed_cleanup_failed}"
        python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_evidence.py" fail >&2 || true
      else
        python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_evidence.py" fail >&2 || true
      fi
    fi
  fi
  exit "$exit_code"
}
trap on_exit EXIT

BACKUP_SQL_GZ="${BACKUP_SQL_GZ:?set BACKUP_SQL_GZ}"
TARGET_PGHOST="${TARGET_PGHOST:?set TARGET_PGHOST}"
TARGET_PGPORT="${TARGET_PGPORT:?set TARGET_PGPORT}"
TARGET_PGUSER="${TARGET_PGUSER:?set TARGET_PGUSER}"
TARGET_PGPASSWORD="${TARGET_PGPASSWORD:?set TARGET_PGPASSWORD}"

export TARGET_PGHOST TARGET_PGPORT TARGET_PGUSER TARGET_PGPASSWORD
export REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER="${REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER:-7664189378775347234}"

ISOLATION_PROOF=""
if ! ISOLATION_PROOF="$(python3 "$ROOT/scripts/ops/alembic_sev1_isolation.py" 2>&1)"; then
  fail_and_exit "isolation" "isolation_gate_failed:${ISOLATION_PROOF}" 2
fi

ISOLATION_PROOF_JSON="$(python3 - <<PY
import json
proof = {}
for line in """${ISOLATION_PROOF}""".splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        proof[k] = v
print(json.dumps(proof))
PY
)"

REHEARSE_DB="karzar_sev1_reh_$(openssl rand -hex 4)"
export PGPASSWORD="$TARGET_PGPASSWORD"

if [[ "$REHEARSE_DB" == "karzar_staging" ]]; then
  fail_and_exit "precheck" "refuse_live_database_name" 2
fi

if ! psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE \"${REHEARSE_DB}\";"; then
  fail_and_exit "create_database" "create_database_failed" 3
fi

if ! gunzip -c "$BACKUP_SQL_GZ" | psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -v ON_ERROR_STOP=1 -q; then
  fail_and_exit "restore" "backup_restore_failed" 4
fi

ALEMBIC_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT version_num FROM alembic_version LIMIT 1")" || fail_and_exit "precheck" "alembic_before_query_failed" 5

AST_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM ast_catalog_execution_batches")" || fail_and_exit "precheck" "ast_count_query_failed" 5

PRODUCTS_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM products WHERE deleted_at IS NULL")" || fail_and_exit "precheck" "products_count_query_failed" 5

READINESS="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c "SELECT 1")" || true
if [[ "$READINESS" != "1" ]]; then
  fail_and_exit "precheck" "database_not_ready_before_upgrade" 5
fi

export REHEARSAL_BEFORE_JSON
REHEARSAL_BEFORE_JSON="$(python3 - <<PY
import json
print(json.dumps({
  "alembic_before": "$ALEMBIC_BEFORE",
  "ast_rows_before": "$AST_BEFORE",
  "products_before": "$PRODUCTS_BEFORE",
}))
PY
)"

export POSTGRES_SERVER="$TARGET_PGHOST"
export POSTGRES_PORT="$TARGET_PGPORT"
export POSTGRES_USER="$TARGET_PGUSER"
export POSTGRES_PASSWORD="$TARGET_PGPASSWORD"
export POSTGRES_DB="$REHEARSE_DB"
export RUN_MIGRATIONS=1
export KARZAR_MIGRATION_MODE=authorized-upgrade
export KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5
export APP_ENV=development
export KARZAR_DATA_PLANE=development
export SECRET_KEY=test-secret-key-with-at-least-32-characters

cd "$ROOT"
if ! alembic upgrade head; then
  fail_and_exit "alembic_upgrade" "alembic_upgrade_failed" 6
fi

export REHEARSE_DB
export REHEARSAL_ISOLATION_PROOF_JSON="$ISOLATION_PROOF_JSON"

if ! python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_verify.py"; then
  fail_and_exit "verify" "post_upgrade_verification_failed" 7
fi

REHEARSAL_SUCCEEDED=1
echo "OK evidence=$EVIDENCE"
