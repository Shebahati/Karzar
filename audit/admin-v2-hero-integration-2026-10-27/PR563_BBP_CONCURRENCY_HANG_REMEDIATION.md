PR #563 — BBP apply-phase concurrency hang (root cause + fix)
UTC: 2026-10-28

## Confirmed failure
- Backend CI run 40526704826, job 122268337232
- Last pytest progress: test_concurrent_base_price_update_during_apply_is_drift @ ~15:03:09Z
- Next test in file order: test_concurrent_product_insert_during_apply_fingerprint_drift (legacy)
- Job canceled @ ~15:26:14Z (25m workflow timeout); pytest orphan-terminated

## Root cause (demonstrated by code + PostgreSQL lock semantics)
During apply on PostgreSQL:
1. Transaction takes `Brand` row `FOR UPDATE` (brand_bulk_pricing_service.py ~515).
2. Race harness patched `_fetch_brand_products` records cohort size then `await competitor_done.wait()` (unbounded).
3. Legacy insert test competitor runs `INSERT INTO products ... brand_id=<locked brand>`.
4. FK validation requires `KEY SHARE` on parent `brands` row → blocked while apply holds `FOR UPDATE`.
5. Apply waits on `competitor_done`; competitor cannot commit until insert completes → **deadlock/hang**.

Row-update competitors (base_price, soft_delete, brand_id change) do not block on brand FK the same way; they proceed.

## Corrective action (test-only; production `FOR UPDATE` unchanged)
1. **Test A** `test_post_confirm_product_insert_fingerprint_drift_409`: insert after confirm, before apply — genuine catalog fingerprint drift → HTTP 409.
2. **Test B** `test_concurrent_product_insert_blocked_until_apply_completes`: `ApplyRaceCoordinator(wait_for_competitor_before_cohort_return=False)` so apply does not wait on competitor commit while holding brand lock; insert blocks until apply completes; verify apply success + insert lands after.
3. **Harness**: bounded `asyncio.wait_for` on all race waits (60s default); `competitor_done.set()` in `finally` to avoid CI hang.
4. **Harness (254ad6b2 follow-up)**: record cohort barrier only on the **first** `_fetch_brand_products` call during apply; the service fetches twice (cohort + live fingerprint). A second fetch after a row-drift competitor overwrote `snapshot_product_count` (e.g. brand_id change → 0).

## CI follow-up (254ad6b2)
- Run 40656538249 @ 254ad6b2: failed fast (52s) — `test_concurrent_brand_id_change_during_apply_conflict` assert snapshot 0==1 (double-fetch overwrite), not a hang.
- tests/bbp_apply_race_harness.py
- tests/test_brand_bulk_pricing_postgres_concurrency.py
- audit/admin-v2-hero-integration-2026-10-27/ADMIN_V2_HERO_INTEGRATION_REPORT.md (this journal)

## Local verification (non-PG)
- AODS fast gates: PASS
- tests/test_aods_registry_no_on_main.py: 7 passed
- tests/test_brand_bulk_pricing*.py (unit/hardening): 22 passed
- Full PG matrix: requires CI disposable endpoint 127.0.0.1:5432 + sentinel (local agent cannot bind host TCP to Docker publish)
