# PR #587 — Owner merge readiness (Abandoned Carts V1)

| Field | Value |
|-------|--------|
| PR | https://github.com/Shebahati/Karzar/pull/587 |
| Branch | `fix/abandoned-carts-v1` |
| Attested HEAD (code + openapi) | `c9d4422703e7474fa40d6c24512b7132f0bcdfe2` |
| Branch tip (CI trigger) | `git rev-parse origin/fix/abandoned-carts-v1` after push |
| Base | `64d748733cbdf3f5fedd6b370015bf791bf8ebf9` |
| Draft | yes until Owner undrafts |

## Owner required fixes (verified)
1. **SKU vs manufacturer code** — `product_sku` preserves catalog `Product.sku`; `manufacturer_code` is separate; Admin shows both when present.
2. **Safe edit links** — no product edit link when `is_missing_product` (deleted/missing catalog row).
3. **Admin tests** — vitest: expansion, line details, newest-first ordering, pagination (`abandoned-cart-cards.test.tsx`, 6 tests).
4. **Backend tie-breaker** — `test_equal_updated_at_orders_by_cart_id_desc` asserts `Cart.id DESC` when `updated_at` ties.
5. **Incomplete valuation** — `cart_value_is_complete=false` when any line cannot be priced; Admin warning copy.
6. **Release runbook** — `03_RELEASE_AND_ROLLBACK.md`: coordinated API + Admin, live Compose pins, rollback image IDs, `BRAND_BULK_PRICE_APPLY_ENABLED=true` and checkout/payment flags preserved.

## CI (re-run on attested HEAD)
- Backend: `lint`, `aods` (openapi gate), `test`
- Frontend: `admin-panel`, `admin-panel-e2e`, `storefront`, `storefront-e2e`, `workflow-lint`, scope gate

## Post-merge deploy
See `03_RELEASE_AND_ROLLBACK.md` — no production mutation in this PR.
