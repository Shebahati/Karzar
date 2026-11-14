#!/usr/bin/env bash
# Local-only validation for PR #598. NO production DB APPLY / SSH / deploy / merge.
# Usage: bash scripts/catalog_target/legacy9_local_verify.sh [snapshot-directory]
set -Eeuo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")/../.." && pwd -P)"
DATA="$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324"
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
  fd304dd51d7266509a01420d934a7e8115ddb1ca4d59703a6857c2fb2ae0fc0b "$DATA/02_LEGACY_9_PRODUCTS.csv" | sha256sum -c -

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
docker image inspect postgres:16-bookworm >/dev/null || {
  echo "BLOCKED: postgres:16-bookworm Docker image unavailable. Fetch explicitly:" >&2
  echo "  docker pull postgres:16-bookworm" >&2
  exit 9
}
PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_pg_isolated.py \
  --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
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
