# 08 — Owner acceptance checklist

- [ ] Percent-only scope accepted; fixed amount deferred.
- [ ] Product scope (all non-deleted brand products in preview; only valid base prices applied) accepted.
- [ ] Discount conflict policy (`new_base < original_price`) accepted.
- [ ] Staging smoke: preview → confirm → apply blocked with flag off.
- [ ] Separate decision to set `BRAND_BULK_PRICE_APPLY_ENABLED=1` in production (not part of this RC).
- [ ] Admin deploy window approved (no checkout/SEP/Hero changes required by this PR).
- [ ] Rollback image tag identified.
- [ ] PG concurrency disposable test run before first production apply (recommended).
