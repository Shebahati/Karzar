#!/usr/bin/env bash
# Disposable restore rehearsal for Alembic SEV1 (NEVER targets live karzar_staging).
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: BACKUP_SQL_GZ=/path/to/karzar_*.sql.gz TARGET_PGHOST=127.0.0.1 \
  TARGET_PGPORT=5439 TARGET_PGUSER=postgres TARGET_PGPASSWORD=... \
  bash scripts/ops/alembic_sev1_disposable_rehearsal.sh

Creates karzar_sev1_reh_<random> database, restores backup, runs read-only
counts, then alembic upgrade head from repo checkout. Refuses POSTGRES_DB
matching karzar_staging on live VPS identifiers when KARZAR_DATA_PLANE=live.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

BACKUP_SQL_GZ="${BACKUP_SQL_GZ:?set BACKUP_SQL_GZ to a local backup artifact}"
TARGET_PGHOST="${TARGET_PGHOST:?set TARGET_PGHOST}"
TARGET_PGPORT="${TARGET_PGPORT:?set TARGET_PGPORT}"
TARGET_PGUSER="${TARGET_PGUSER:?set TARGET_PGUSER}"
TARGET_PGPASSWORD="${TARGET_PGPASSWORD:?set TARGET_PGPASSWORD}"
REHEARSE_DB="karzar_sev1_reh_$(openssl rand -hex 4)"

if [[ "${KARZAR_DATA_PLANE:-}" == "live" ]]; then
  echo "FATAL: refuse rehearsal while KARZAR_DATA_PLANE=live" >&2
  exit 2
fi
if [[ "${POSTGRES_DB:-}" == "karzar_staging" && "${TARGET_PGHOST:-}" != "127.0.0.1" ]]; then
  echo "FATAL: refuse karzar_staging on non-local host" >&2
  exit 2
fi

export PGPASSWORD="$TARGET_PGPASSWORD"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
EVIDENCE="$ROOT/audit/alembic-sev1-reconciliation-20261028/DISPOSABLE_REHEARSAL_RESULT.json"

psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE \"${REHEARSE_DB}\";"

gunzip -c "$BACKUP_SQL_GZ" | psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -v ON_ERROR_STOP=1 -q

ALEMBIC_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT version_num FROM alembic_version LIMIT 1")"
AST_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM ast_catalog_execution_batches" 2>/dev/null || echo NA)"
PRODUCTS_BEFORE="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM products WHERE deleted_at IS NULL")"

export POSTGRES_SERVER="$TARGET_PGHOST"
export POSTGRES_PORT="$TARGET_PGPORT"
export POSTGRES_USER="$TARGET_PGUSER"
export POSTGRES_PASSWORD="$TARGET_PGPASSWORD"
export POSTGRES_DB="$REHEARSE_DB"
export RUN_MIGRATIONS=1
export APP_ENV=development
export KARZAR_DATA_PLANE=development
export SECRET_KEY=test-secret-key-with-at-least-32-characters

cd "$ROOT"
alembic upgrade head

ALEMBIC_AFTER="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT version_num FROM alembic_version LIMIT 1")"
HERO_TABLES="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_name LIKE 'hero_design_%'")"
PRODUCTS_AFTER="$(psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d "$REHEARSE_DB" -At -c \
  "SELECT COUNT(*) FROM products WHERE deleted_at IS NULL")"

mkdir -p "$(dirname "$EVIDENCE")"
python3 - <<PY
import json, hashlib, pathlib
backup = pathlib.Path("$BACKUP_SQL_GZ")
payload = {
  "status": "DISPOSABLE_REHEARSAL_COMPLETED",
  "database": "$REHEARSE_DB",
  "backup_sha256": hashlib.sha256(backup.read_bytes()).hexdigest(),
  "alembic_before": "$ALEMBIC_BEFORE",
  "alembic_after": "$ALEMBIC_AFTER",
  "ast_rows_before": "$AST_BEFORE",
  "hero_table_count_after": int("$HERO_TABLES"),
  "products_before": int("$PRODUCTS_BEFORE"),
  "products_after": int("$PRODUCTS_AFTER"),
  "expected_head": "g9h0i1j2k3l4",
}
pathlib.Path("$EVIDENCE").write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
print(json.dumps(payload, indent=2))
PY

psql -h "$TARGET_PGHOST" -p "$TARGET_PGPORT" -U "$TARGET_PGUSER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE \"${REHEARSE_DB}\" WITH (FORCE);"

echo "OK evidence=$EVIDENCE"
