#!/usr/bin/env bash
# Synthetic Alembic SEV1 rehearsal (d2e3 -> j0k1) on attested disposable PostgreSQL only.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck source=alembic_sev1_psql_lib.sh
source "$ROOT/scripts/ops/alembic_sev1_psql_lib.sh"
EVIDENCE="$ROOT/audit/alembic-sev1-reconciliation-20261028/SYNTHETIC_REHEARSAL_RESULT.json"
export REHEARSAL_EVIDENCE_PATH="$EVIDENCE"
export REHEARSAL_KIND=synthetic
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
  if ! drop_err="$(rehearsal_psql postgres -c "DROP DATABASE IF EXISTS \"${REHEARSE_DB}\" WITH (FORCE);" 2>&1)"; then
    REHEARSAL_CLEANUP_ERROR="drop_database_failed:${drop_err}"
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

REHEARSE_DB="karzar_sev1_syn_$(openssl rand -hex 4)"
export PGPASSWORD="$TARGET_PGPASSWORD"

if ! rehearsal_psql postgres -c "CREATE DATABASE \"${REHEARSE_DB}\";"; then
  fail_and_exit "create_database" "create_database_failed" 3
fi

export POSTGRES_SERVER="$TARGET_PGHOST"
export POSTGRES_PORT="$TARGET_PGPORT"
export POSTGRES_USER="$TARGET_PGUSER"
export POSTGRES_PASSWORD="$TARGET_PGPASSWORD"
export POSTGRES_DB="$REHEARSE_DB"
export APP_ENV=development
export KARZAR_DATA_PLANE=development
export SECRET_KEY=test-secret-key-with-at-least-32-characters
export KARZAR_DISABLE_EXTERNAL_INTEGRATIONS=1

if ! rehearsal_alembic "$REHEARSE_DB" upgrade d2e3f4a5b6c7; then
  fail_and_exit "alembic_bootstrap" "alembic_upgrade_d2e3_failed" 4
fi

export REHEARSE_DB
BEFORE_LINES=""
if ! BEFORE_LINES="$(python3 "$ROOT/scripts/ops/alembic_sev1_synthetic_bootstrap.py" 2>&1)"; then
  fail_and_exit "synthetic_seed" "synthetic_bootstrap_failed:${BEFORE_LINES}" 5
fi

export REHEARSAL_BEFORE_JSON
REHEARSAL_BEFORE_JSON="$(python3 - <<PY
import json
payload = {}
for line in """${BEFORE_LINES}""".splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        payload[k] = v
print(json.dumps(payload))
PY
)"

export REHEARSAL_REPO_ROOT="$ROOT"
export ADMIN_STEP_UP_PIN="${ADMIN_STEP_UP_PIN:-93827461}"
export REHEARSAL_PYTHON_SITE_PACKAGES="${REHEARSAL_PYTHON_SITE_PACKAGES:-/home/shebahati/Projects/Karzar/.venv/lib/python3.12/site-packages}"

export RUN_MIGRATIONS=1
export KARZAR_MIGRATION_MODE=authorized-upgrade
export KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5

if ! rehearsal_alembic "$REHEARSE_DB" upgrade head; then
  fail_and_exit "alembic_upgrade" "alembic_upgrade_failed" 6
fi

export REHEARSAL_ISOLATION_PROOF_JSON="$ISOLATION_PROOF_JSON"
if ! python3 "$ROOT/scripts/ops/alembic_sev1_rehearsal_verify.py"; then
  fail_and_exit "verify" "post_upgrade_verification_failed" 7
fi

REHEARSAL_SUCCEEDED=1
echo "OK evidence=$EVIDENCE"
