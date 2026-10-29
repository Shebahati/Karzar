# PR #566 — disposable integration fix evidence

**PR:** #566 · **Base:** post-#564 `main` · **Production:** `HOLD_NO_APPLY`

## CLI dry-run fix

| Item | Detail |
|------|--------|
| Bug | `load_update_plan` returns `UpdatePlanRow`; CLI used dict subscript on rows |
| Fix | `scripts/ops/ast_price_catalog_apply_once.py` → `r.product_id` |
| Regression | `tests/test_ast_price_catalog_apply_once_dry_run.py` (temp audit dir, mock DB connect) |

## Reconcile / canary (test-only mock)

**Verified source archive SHA256:** `976fca74faabd4fb62bb57feb396450717c32b660efa2200db0a94b032d55a8b` (`AST(2).zip`, off-repo owner bundle)

| Input (owner-aligned, off-repo) | SHA256 | Rows (incl. header) |
|-----------------------------------|--------|---------------------|
| `supplier_price_candidates_NOT_FOR_APPLY.csv` | `184d6e401efcf96739e0d36ba5175f762c3350614729ecb962b56b427d956dde` | 3253 |
| `CATALOG_SNAPSHOT_20261024.csv` | `1e8a888adb06e431d3a21087fcd9eb3eb92044f3b00eb6f6a575db4da45677fd` | 2278 |
| `CATEGORIES_SNAPSHOT_20261024.csv` | `aef8fbcc0cf10c2afc544953601674cd620bd3ba72560b35409227f96b62061a` | 136 |
| `source_documents.csv` | `6e0b14081d6a298a49402556a242f92a2834ffe4e7d1125e2936d53bfdae0cdc` | 23 |

**Re-run reconcile (workstation, temp `audit_dir`):** `UPDATE=1`, `HOLD=2910`, `REJECTED=168`, `ledger_balance_check=True`. Same outcome on PR #552 reconcile code — not a port regression.

**1706 vs 1:** Sanitized owner UPDATE manifest (`ba2eb378…`, 1706 rows) is a **historical point-in-time APPLY artifact**. Successful ledger test with mocked `write_update_canary_artifacts` does **not** reproduce that manifest. Independent proof of the 1706 cohort vs today’s snapshot re-run remains **owner/analyst follow-up**, not asserted by this commit.

**Canary:** Production minimum remains `STAGE1_COUNT + STAGE2_COUNT` (55). Mock applies **only** in `test_run_reconcile_ledger_balances`; `test_canary_partition_minimum_still_enforced` keeps the gate.

## Disposable PostgreSQL (local integration)

Isolated container/volume, dedicated port (not shared `:5432` services), sentinel `karzar-pr566-disposable-pg-v1`. Rollback/canary/manifest AST tests passed locally; synthetic product price unchanged after suite.

## Verification snapshot (pre-commit)

- `pytest tests/test_ast_price_catalog_*`: 48 passed (workstation env)
- Alembic graph unit tests: pass
- AODS: pass before adding this doc (registry row may be required on CI for this file)

**Unchanged:** sanitized manifest digests, trust anchor, canary constants, production APPLY gates.
