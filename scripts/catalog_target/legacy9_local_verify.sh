#!/usr/bin/env bash
# Local-only validation for PR #598. NO production DB APPLY / SSH / deploy / merge.
# Usage: bash scripts/catalog_target/legacy9_local_verify.sh [snapshot-directory]
set -Eeuo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")/../.." && pwd -P)"
DATA="$HOME/Downloads/KARZAR_LEGACY9_LIVE_READONLY_20261116_122047"
if [[ "$#" -gt 0 ]]; then DATA="$1"; fi
OUT="$HOME/Downloads/KARZAR_PR598_LOCAL_GATES_$(date +%Y%m%d_%H%M%S)"
mkdir -p -- "$OUT"
trap 'rc=$?; echo "PR598_LOCAL_GATES_EXIT=$rc"; echo "REPORT_DIR=$OUT"; exit "$rc"' EXIT

cd "$ROOT"
echo "=== GUARD operator worktree ==="
BRANCH="$(git branch --show-current)"
[[ "$BRANCH" == "fix/issue-354-legacy9-taxonomy-resolution" ]] || {
  echo "BLOCKED: wrong branch: $BRANCH" >&2; exit 4;
}
[[ -z "$(git status --porcelain)" ]] || {
  echo "BLOCKED: uncommitted worktree changes" >&2; exit 5;
}

echo "=== READ-ONLY source snapshots ==="
test -f "$DATA/01_ALL_CATEGORIES.csv"
test -f "$DATA/02_LEGACY_9_PRODUCTS.csv"
printf '%s  %s\n' \
  bdfb6a39d87120a882cf12484dcf309a629c283cc675281cb08cf399df4c31db "$DATA/01_ALL_CATEGORIES.csv" \
  aef37ff484b009dc294082594bbfe4e449bdc9f23c6a8790c8b850ad051bd969 "$DATA/02_LEGACY_9_PRODUCTS.csv" | sha256sum -c -

echo "=== Python offline regression tests ==="
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s tests -p 'test_legacy9_migration.py' -v 2>&1 \
  | tee "$OUT/01-python-unittest.log"

echo "=== Exact snapshot / SKU baseline audit ==="
PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_migration.py audit \
  --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --output "$OUT/read-only-audit" 2>&1 \
  | tee "$OUT/02-readonly-audit.log"

echo "=== Disposable PostgreSQL 16 integration ==="
# This test NEVER uses the live database name or the VPS Docker daemon.
# No published ports, no host networking, no volumes; container is cleaned.
command -v docker >/dev/null
[[ -z "${DOCKER_HOST:-}" && -z "${DOCKER_CONTEXT:-}" ]] || {
  echo "BLOCKED: Docker override" >&2; exit 9;
}
[[ "$(hostname)" != "srv5944957438" ]] || {
  echo "BLOCKED: production host" >&2; exit 9;
}
DOCKER_ENDPOINT="$(docker context inspect "$(docker context show)" --format '{{.Endpoints.docker.Host}}')"
[[ "$DOCKER_ENDPOINT" == unix:///* ]] || {
  echo "BLOCKED: nonlocal Docker socket" >&2; exit 9;
}
DOCKER_DAEMON="$(docker info --format '{{.Name}}')"
[[ "$DOCKER_DAEMON" != "srv5944957438" && "$DOCKER_DAEMON" != *karzar-vps* ]] || {
  echo "BLOCKED: production Docker daemon" >&2; exit 9;
}
if docker image inspect postgres:16-bookworm >/dev/null 2>&1; then
  PG_IMAGE=postgres:16-bookworm
elif docker image inspect postgres:16-alpine >/dev/null 2>&1; then
  PG_IMAGE=postgres:16-alpine
else
  echo "BLOCKED: no approved local PostgreSQL 16 image" >&2
  exit 9
fi
echo "ISOLATED_POSTGRES_IMAGE=$PG_IMAGE"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_pg_isolated.py \
  --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --image "$PG_IMAGE" \
  --report "$OUT/03-isolated-postgres.json" 2>&1 \
  | tee "$OUT/03-isolated-postgres.log"

echo "=== Storefront navigation checks ==="
(
  cd frontend/Storefront
  npm ci --prefer-offline --no-audit --no-fund
  npx vitest run src/config/__tests__/buyer-navigation.test.ts
  npm run typecheck
  npx eslint src/config/buyer-navigation.ts src/config/__tests__/buyer-navigation.test.ts
) 2>&1 | tee "$OUT/04-storefront-local.log"

echo "PR598_LOCAL_GATES_PASS"
echo "REPORT_DIR=$OUT"
