#!/usr/bin/env bash
# PR598 Step9: local tests on the exact CURRENT PR code. NO VPS, SQL Production,
# migration APPLY, Merge, Deploy, Docker pull or remote Docker context.
set -Eeuo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
DATA="${1:-$HOME/Downloads/KARZAR_PR598_LIVE_READONLY_20261117_113242}"
LEDGER="$ROOT/audit/taxonomy-legacy9-20261114/rebases/20261118/owner_approved_550_review_only.json"
REPORT="$HOME/Downloads/KARZAR_PR598_STEP9_CODE_VERIFY_$(date +%Y%m%d_%H%M%S)"
mkdir -p -- "$REPORT"
trap 'rc=$?; echo "STEP9_CODE_GATES_EXIT=$rc"; echo "REPORT_DIR=$REPORT"; exit "$rc"' EXIT

echo "========== SAFE GIT BRANCH =========="
[[ "$(git -C "$ROOT" branch --show-current)" == "fix/issue-354-legacy9-taxonomy-resolution" ]] || {
  echo "BLOCKED: not PR598 branch" >&2; exit 2;
}
[[ -z "$(git -C "$ROOT" status --porcelain)" ]] || {
  echo "BLOCKED: local uncommitted modifications" >&2; exit 2;
}
git -C "$ROOT" rev-parse HEAD
test -f "$DATA/01_ALL_CATEGORIES.csv"
test -f "$DATA/02_LOCKED_1385_PRODUCTS.csv"
test -f "$DATA/SUMMARY.json"
test -f "$LEDGER"

cd "$ROOT"
echo "========== SOURCE LIVE READONLY RECEIPT =========="
python3 - "$DATA" <<'PY'
import hashlib, json, pathlib, sys
p = pathlib.Path(sys.argv[1])
r = json.loads((p / "SUMMARY.json").read_text(encoding="utf-8"))
expected = {
 "result": "PASS",
 "mode": "LIVE_READ_ONLY_SINGLE_REPEATABLE_READ_TRANSACTION",
 "locked_plan_rows": 1385,
 "fetched_locked_product_rows": 1385,
 "fetched_categories": 135,
 "current_legacy_cohort_rows": 1385,
 "additional_live_ids_in_old_categories": 0,
 "product_drift_events": 0,
 "category_drift_events": 0,
 "category_structure_matches_locked": True,
 "allow_production_apply": False,
}
assert all(r.get(k) == value for k, value in expected.items()), "snapshot summary mismatch"
proof = r.get("read_only_proof", {})
assert proof.get("transaction_read_only") == "on"
assert proof.get("database_name") == "karzar_staging"
sha = lambda f: hashlib.sha256((p / f).read_bytes()).hexdigest()
assert sha("01_ALL_CATEGORIES.csv") == "13872d8ab0957c0e57194cc31901b4bebed1271c880710dc790929c538c08a86"
for name in ("04_ROW_DIFFS.csv", "05_CATEGORY_DIFFS.csv", "06_EXTRA_LEGACY_IDS.csv"):
 with (p / name).open(encoding="utf-8-sig") as f:
  assert len(f.readlines()) == 1, f"unexpected diff content: {name}"
print("STEP9_HISTORICAL_READONLY_RECEIPT_PASS (not a fresh live snapshot)")
PY

echo "========== PYTHON TESTS 377 OLD + 550 NEW =========="
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests \
  -p 'test_legacy9*.py' -v 2>&1 | tee "$REPORT/01-python-tests.log"

echo "========== REVIEW OVERLAY AUDIT (NO DB) =========="
PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_migration.py audit \
  --products "$DATA/02_LOCKED_1385_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --review-ledger "$LEDGER" \
  --output "$REPORT/02-readonly-overlay" \
  2>&1 | tee "$REPORT/02-readonly-audit.log"

echo "========== LOCAL DOCKER GUARDS =========="
[[ -z "${DOCKER_HOST:-}" && -z "${DOCKER_CONTEXT:-}" ]] || {
 echo "BLOCKED: remote Docker environment override" >&2; exit 9;
}
endpoint="$(docker context inspect "$(docker context show)" --format '{{.Endpoints.docker.Host}}')"
[[ "$endpoint" == unix:///* ]] || {
 echo "BLOCKED: non-local Docker socket" >&2; exit 9;
}
daemon="$(docker info --format '{{.Name}}')"
[[ "$daemon" != "srv5944957438" && "$daemon" != *karzar-vps* ]] || {
 echo "BLOCKED: Production Docker daemon" >&2; exit 9;
}
docker image inspect postgres:16-alpine >/dev/null
echo "LOCAL_DOCKER_OK=$daemon $endpoint"

echo "========== EXACT PR MIGRATION SQL IN DISPOSABLE PG16 =========="
PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_pg_isolated.py \
  --products "$DATA/02_LOCKED_1385_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --review-ledger "$LEDGER" \
  --image postgres:16-alpine \
  --report "$REPORT/03-isolated-postgres.json" \
  2>&1 | tee "$REPORT/03-isolated-postgres.log"

echo "========== STOREFRONT VITEST / TS / ESLINT =========="
(
  cd frontend/Storefront
  if [[ ! -x node_modules/.bin/vitest || ! -x node_modules/.bin/eslint ]]; then
    echo "FRONTEND_DEPS_MISSING: install exact lockfile deps separately; no automatic network install" >&2
    exit 11
  fi
  ./node_modules/.bin/vitest run src/config/__tests__/buyer-navigation.test.ts
  npm run typecheck
  ./node_modules/.bin/eslint src/config/buyer-navigation.ts src/config/__tests__/buyer-navigation.test.ts
) 2>&1 | tee "$REPORT/04-storefront.log"

echo "STEP9_CODE_GATES_PASS"
echo "REPORT_DIR=$REPORT"
