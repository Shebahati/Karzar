#!/usr/bin/env bash
# VPS-only: production Alembic authorized-upgrade one-shot (live env from lathe_api).
set -euo pipefail
RELEASE_ID="sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6"
PROD_SID="7664189378775347234"
POSTGRES_DB="karzar_staging"
DISP_SID="7703896985343488034"
NET="karzar_karzar"
ENV_FILE="/tmp/karzar_migration_one_shot.env"
LOG="/tmp/karzar_migration_one_shot.log"

docker inspect lathe_api --format '{{range .Config.Env}}{{println .}}{{end}}' > "$ENV_FILE"
# Strip runtime-only vars that would block one-shot or point at wrong host.
grep -v -E '^(KARZAR_MIGRATION_MODE|RUN_MIGRATIONS|KARZAR_EXPECTED_ALEMBIC_HEAD|KARZAR_EXPECTED_PRODUCTION_SID|KARZAR_FORBIDDEN_PRODUCTION_SID|KARZAR_EXPECTED_POSTGRES_DB|POSTGRES_SERVER)=' \
  "$ENV_FILE" > "${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "$ENV_FILE"

{
  echo "POSTGRES_SERVER=db"
  echo "POSTGRES_DB=${POSTGRES_DB}"
  echo "KARZAR_EXPECTED_POSTGRES_DB=${POSTGRES_DB}"
  echo "KARZAR_EXPECTED_PRODUCTION_SID=${PROD_SID}"
  echo "KARZAR_FORBIDDEN_PRODUCTION_SID=${DISP_SID}"
  echo "KARZAR_MIGRATION_MODE=authorized-upgrade"
  echo "RUN_MIGRATIONS=1"
  echo "KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5"
} >> "$ENV_FILE"

echo "MIGRATION_START_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
set +e
docker run --rm \
  --network "$NET" \
  --entrypoint "" \
  --env-file "$ENV_FILE" \
  "$RELEASE_ID" \
  sh -ec 'python3 /app/scripts/ops/karzar_alembic_revision_inspect.py migration-gate \
    --mode authorized-upgrade --expected j0k1l2m3n4o5 --run-migrations 1' \
  2>&1 | tee "$LOG"
EXIT=${PIPESTATUS[0]}
set -e
echo "MIGRATION_EXIT=$EXIT"
rm -f "$ENV_FILE"
exit "$EXIT"
