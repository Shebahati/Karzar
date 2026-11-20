# PR #598 — Step 9 code-review and isolated 550-row test gates

**Status:** REVIEW CANDIDATE ONLY — NO PRODUCTION APPLY, MERGE, DEPLOY, OR CATEGORY CREATION.

Owner authorization on 2026-11-18 is limited to **Git code edits on the existing PR #598 branch and tests/diff review**. It is not a release or production DB authorization. Prior decision ledger is the source of exact row/category meaning.

## Scope implemented on the PR branch

- Immutable original 1,385-row CSV plan and evidence remain unchanged.
- `rebases/20261118/owner_approved_550_review_only.json` is an explicit, digest-bound classification overlay: 550 approved ID/destination pairs, 58 existing destinations, 492 new destinations (17 nonempty concepts), 835 protected rows. The optional 18th leaf is not created.
- `legacy9_step9_overlay.py` validates the historic audit and builds a **separate in-memory** release-review plan. It does not connect to the database, authorize production or edit frozen CSVs.
- `legacy9_migration.py --review-ledger PATH` activates that overlay; without this opt-in, the old historical 377 path remains as-is. A separate, content- and snapshot-bound owner-release file is still mandatory before SQL preparation; COMMIT additionally requires `authorize_production_apply=true`.
- Owner-approved canonical category slug must equal the approved value; arbitrary alternate slugs are rejected.
- `legacy9_pg_isolated.py --review-ledger PATH` tests the **same SQL renderer** as the PR implementation against a disposable PostgreSQL 16 (expected 550 move records/17 new category rows) while preserving the original 377-case test path. Safety guard refuses remote Docker contexts and the Production VPS daemon.
- Buyer navigation resolves all 18 conceptual leaves ONLY if a matching real live `(parent_id, name, slug)` exists with positive product count. No synthetic category IDs or premature empty pages.

## Operator laptop test procedure (NO PRODUCTION)

In a clean local checkout of branch `fix/issue-354-legacy9-taxonomy-resolution` at the current PR head, use these exact local read-only Nov17 snapshot files:

```bash
ROOT="$HOME/Projects/Karzar-worktrees/pr598-legacy9"
DATA="$HOME/Downloads/KARZAR_PR598_LIVE_READONLY_20261117_113242"
LEDGER="$ROOT/audit/taxonomy-legacy9-20261114/rebases/20261118/owner_approved_550_review_only.json"
REPORT="$HOME/Downloads/KARZAR_PR598_STEP9_CODE_GATES"
mkdir -p "$REPORT"
cd "$ROOT"

PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_legacy9*.py' -v \
  2>&1 | tee "$REPORT/01-unittests.log"

PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_migration.py audit \
  --products "$DATA/02_LOCKED_1385_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --review-ledger "$LEDGER" \
  --output "$REPORT/02-readonly-audit" \
  2>&1 | tee "$REPORT/02-readonly-audit.log"

PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_pg_isolated.py \
  --products "$DATA/02_LOCKED_1385_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --review-ledger "$LEDGER" \
  --image postgres:16-alpine \
  --report "$REPORT/03-isolated-postgres.json" \
  2>&1 | tee "$REPORT/03-isolated-postgres.log"

(
  cd frontend/Storefront
  npx --no-install vitest run src/config/__tests__/buyer-navigation.test.ts
  npm run typecheck
  npx --no-install eslint src/config/buyer-navigation.ts src/config/__tests__/buyer-navigation.test.ts
) 2>&1 | tee "$REPORT/04-storefront.log"
```

**Run these commands only with a verified local Docker daemon and existing `postgres:16-alpine` image**; the isolated PG script enforces the guards itself. Do not use `docker pull`, VPS SSH, production psql, or an owner production-release artifact. If `npx --no-install` cannot find local node_modules, report a `FRONTEND_DEPS_MISSING` blocker; separately decide whether local `npm ci` is appropriate.

Expected checks:
- Original 26 historic unit tests plus new Step-9 overlay tests pass. No old 377-only historical test should be silently deleted or rewritten.
- Overlay: exactly 550 approved rows, 58 existing, 492 new, 835 protected and 17 nonempty new leaves; `OEM_LATHE_CHUCK_SPARES` remains future optional only.
- New PG16 sandbox: synthetic 1,385 products, 135 categories initially; 17 added (152 total); 550 forward and 550 reversal audit records; protected 835 assignments never move; after rollback all 1,385 original assignments restored; duplicate rollback blocked.
- Tests must block forged slug, changed name SHA, wrong original category, unauthorised product, fabricated category, and mismatched owner release file.
- Frontend nav tests cover all 18 proposed concepts, missing category, empty category, ambiguous duplicate, wrong name/parent/slug.

## Gates NOT closed by a local test success

- Git change diff and independent owner review.
- Fresh live `READ ONLY` full identity/category/slug collision check on the final candidate; Nov17 snapshot is historical.
- Real HTTP SEO/canonical/sitemap/old-category-link checks once appropriate staging exists.
- Production APPLY, Git Merge and Deploy require **separate explicit owner instructions**.

**Never edit** `owner_release_template.json` to turn on `authorize_production_apply` as part of testing.
