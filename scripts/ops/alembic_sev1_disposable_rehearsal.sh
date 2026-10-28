#!/usr/bin/env bash
# Disposable restore rehearsal for Alembic SEV1 — fail-closed isolation + post-checks.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  REHEARSAL_DEDICATED_PG=1 \
  REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER=<non-live pg_control_system id> \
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

fail_report() {
  local reason="$1"
  mkdir -p "$(dirname "$EVIDENCE")"
  python3 - <<PY
import json, pathlib
payload = {
  "status": "DISPOSABLE_REHEARSAL_FAILED",
  "error": """${reason}""",
  "database": "${REHEARSE_DB:-}",
}
pathlib.Path("""${EVIDENCE}""").write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
print(json.dumps(payload, indent=2))
PY
}

cleanup_db() {
  if [[ -z "${REHEARSE_DB:-}" ]]; then
    return 0
  fi
  export PGPASSWORD="$TARGET_PGPASSWORD"
  psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"${REHEARSE_DB}\" WITH (FORCE);" >/dev/null 2>&1 || true
}

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
EVIDENCE="$ROOT/audit/alembic-sev1-reconciliation-20261028/DISPOSABLE_REHEARSAL_RESULT.json"
REHEARSE_DB=""

trap 'cleanup_db' EXIT

BACKUP_SQL_GZ="${BACKUP_SQL_GZ:?set BACKUP_SQL_GZ}"
TARGET_PGHOST="${TARGET_PGHOST:?set TARGET_PGHOST}"
TARGET_PGPORT="${TARGET_PGPORT:?set TARGET_PGPORT}"
TARGET_PGUSER="${TARGET_PGUSER:?set TARGET_PGUSER}"
TARGET_PGPASSWORD="${TARGET_PGPASSWORD:?set TARGET_PGPASSWORD}"

export TARGET_PGHOST TARGET_PGPORT TARGET_PGUSER TARGET_PGPASSWORD
export REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER="${REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER:-7664189378775347234}"

ISOLATION_PROOF="$(python3 "$ROOT/scripts/ops/alembic_sev1_isolation.py")" || {
  fail_report "isolation_gate_failed"
  exit 2
}

REHEARSE_DB="karzar_sev1_reh_$(openssl rand -hex 4)"
export PGPASSWORD="$TARGET_PGPASSWORD"

if [[ "$REHEARSE_DB" == "karzar_staging" ]]; then
  fail_report "refuse_live_database_name"
  exit 2
fi

psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE \"${REHEARSE_DB}\";"

gunzip -c "$BACKUP_SQL_GZ" | psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -v ON_ERROR_STOP=1 -q

ALEMBIC_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT version_num FROM alembic_version LIMIT 1")"
AST_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM ast_catalog_execution_batches")"
PRODUCTS_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM products WHERE deleted_at IS NULL")"

READINESS="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c "SELECT 1")"
if [[ "$READINESS" != "1" ]]; then
  fail_report "database_not_ready_before_upgrade"
  exit 3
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
export KARZAR_EXPECTED_ALEMBIC_HEAD=g9h0i1j2k3l4
export APP_ENV=development
export KARZAR_DATA_PLANE=development
export SECRET_KEY=test-secret-key-with-at-least-32-characters

cd "$ROOT"
if ! alembic upgrade head; then
  fail_report "alembic_upgrade_failed"
  exit 4
fi

export REHEARSE_DB
export REHEARSAL_EVIDENCE_PATH="$EVIDENCE"
export BACKUP_SQL_GZ
export REHEARSAL_ISOLATION_PROOF_JSON
REHEARSAL_ISOLATION_PROOF_JSON="$(python3 - <<PY
import json, os
proof = {}
for line in """${ISOLATION_PROOF}""".splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        proof[k] = v
print(json.dumps(proof))
PY
)"

if ! python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_verify.py"; then
  exit 5
fi

echo "OK evidence=$EVIDENCE"
