# 01 — Baseline audit (pre-change)

**Date:** 2026-11-07  
**Repository:** `Shebahati/Karzar`  
**Base:** `origin/main` @ `a700705286ec60dc4f68abcf2b415b4a3b09c7bd`  
**Working tree (start):** clean on `docs/post-migration-runbook-corrections` (same SHA as merged main)

## Completed capabilities

| Area | Status |
|------|--------|
| Backend preview/confirm/apply/history | Implemented (`app/services/brand_bulk_pricing_service.py`, endpoints under `/api/v1/admin/brand-bulk-pricing/`) |
| Drift / manifest / fingerprint / idempotency / advisory lock | Present and tested |
| Admin route `/catalog/brand-bulk-pricing` | Present in nav |
| Alembic brand pricing tables | Merged via PR #554 lineage |
| Step-up on apply | Wired |

## Definite issues (pre-change)

1. **Frontend `fixed` mode** exposed while API schema is `percent` only → 422 on preview.
2. **Preview table capped at 100 rows** (`slice(0, 100)`).
3. **Stale preview:** changing brand/percent/direction did not invalidate confirm/apply state.
4. **Preview UX:** missing financial summary, pagination, CSV, Persian conflict text, full columns.
5. **API preview line** lacked `product_name` and inactive/unavailable counts for transparent scope display.

## Risks

- Production **Admin image** may lag `main` (historical note: deploy 2026-11-04, admin commit `3d21491`); RC requires **admin-only deploy** after merge.
- Apply flag **off by default** — operators may misread preview as apply.
- PG concurrency tests require disposable DB + env sentinels (not run in default CI locally).

## Frontend / backend alignment (pre-change)

- Backend: percent-only request model; service still contains fixed math for enum future use.
- Frontend: percent + fixed selector.

## Migration

- **No new migration** required for this RC (display-only API fields).

## Historical production notes (stale until re-verified)

See `audit/production-maintenance-go-gate-20261103/` — API deployed, alembic `j0k1l2m3n4o5`, `BRAND_BULK_PRICE_APPLY_ENABLED=False`.
