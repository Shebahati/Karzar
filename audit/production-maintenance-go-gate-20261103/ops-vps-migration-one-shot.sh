#!/usr/bin/env bash
# VPS-only: Alembic authorized-upgrade one-shot (live env from lathe_api).
#
# FUTURE maintenance only. Production completed 2026-11-04 at head j0k1l2m3n4o5.
# Refuses to run when the database is already at the expected head.
# Does not print or persist secrets outside a private temp directory.
set -euo pipefail

RELEASE_ID="sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6"
PROD_SID="7664189378775347234"
POSTGRES_DB="karzar_staging"
DISP_SID="7703896985343488034"
NET="karzar_karzar"
EXPECTED_HEAD="j0k1l2m3n4o5"

SECURE_DIR=""
cleanup() {
  if [[ -n "${SECURE_DIR}" && -d "${SECURE_DIR}" ]]; then
    rm -rf "${SECURE_DIR}"
  fi
}
trap cleanup EXIT INT TERM HUP

SECURE_DIR="$(mktemp -d)"
chmod 700 "${SECURE_DIR}"
ENV_FILE="${SECURE_DIR}/migration.env"
LOG="${SECURE_DIR}/migration.log"
umask 077

CURRENT_HEAD="$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc \
  "SELECT version_num FROM alembic_version;" 2>/dev/null || true)"
if [[ "${CURRENT_HEAD}" == "${EXPECTED_HEAD}" ]]; then
  echo "REFUSE: alembic_version already ${EXPECTED_HEAD}; do not re-run migration one-shot on this cluster."
  exit 2
fi

docker inspect lathe_api --format '{{range .Config.Env}}{{println .}}{{end}}' >"${ENV_FILE}"
grep -v -E '^(KARZAR_MIGRATION_MODE|RUN_MIGRATIONS|KARZAR_EXPECTED_ALEMBIC_HEAD|KARZAR_EXPECTED_PRODUCTION_SID|KARZAR_FORBIDDEN_PRODUCTION_SID|KARZAR_EXPECTED_POSTGRES_DB|POSTGRES_SERVER)=' \
  "${ENV_FILE}" >"${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "${ENV_FILE}"

{
  echo "POSTGRES_SERVER=db"
  echo "POSTGRES_DB=${POSTGRES_DB}"
  echo "KARZAR_EXPECTED_POSTGRES_DB=${POSTGRES_DB}"
  echo "KARZAR_EXPECTED_PRODUCTION_SID=${PROD_SID}"
  echo "KARZAR_FORBIDDEN_PRODUCTION_SID=${DISP_SID}"
  echo "KARZAR_MIGRATION_MODE=authorized-upgrade"
  echo "RUN_MIGRATIONS=1"
  echo "KARZAR_EXPECTED_ALEMBIC_HEAD=${EXPECTED_HEAD}"
} >>"${ENV_FILE}"
chmod 600 "${ENV_FILE}"

echo "MIGRATION_START_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
set +e
docker run --rm \
  --network "${NET}" \
  --entrypoint "" \
  --env-file "${ENV_FILE}" \
  "${RELEASE_ID}" \
  sh -ec 'python3 /app/scripts/ops/karzar_alembic_revision_inspect.py migration-gate \
    --mode authorized-upgrade --expected j0k1l2m3n4o5 --run-migrations 1' \
  >"${LOG}" 2>&1
EXIT=$?
set -e
# Emit gate output without re-printing env file contents.
cat "${LOG}"
echo "MIGRATION_EXIT=${EXIT}"
exit "${EXIT}"
