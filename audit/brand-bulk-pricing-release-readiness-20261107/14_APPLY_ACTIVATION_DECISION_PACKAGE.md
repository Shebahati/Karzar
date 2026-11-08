# 14 — Apply activation decision package (Owner, post–admin deploy)

**Status:** `BRAND_BULK_APPLY_OWNER_DECISION_PENDING`

This mission **does not** enable apply.

## Evidence already on merge SHA

- Backend preview/confirm/apply service with drift, idempotency, advisory lock
- CI: 12× `test_brand_bulk_pricing_postgres_concurrency.py` on disposable PostgreSQL
- Default `BRAND_BULK_PRICE_APPLY_ENABLED=False`

## Owner must decide separately

1. Pilot brand + max SKU count + maintenance window
2. Enable runtime flag with rollback plan for prices (manual; no auto undo)
3. Step-up PIN policy reaffirmed
4. Emergency disable procedure (flag off + verify 403)

## Preconditions before enablement

- [ ] Admin UI deployed and preview smoke accepted
- [ ] Disposable PG concurrency accepted from CI logs
- [ ] Business sign-off on percent-only + discount conflict rules
- [ ] Inventory/ops notified (base_price changes only)
