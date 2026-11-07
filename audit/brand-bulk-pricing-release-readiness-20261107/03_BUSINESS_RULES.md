# 03 — Business rules (Brand Bulk Pricing)

## Scope (apply cohort)

- `Product.brand_id == selected_brand_id`
- `Product.deleted_at IS NULL`
- **Included in preview lines:** all non-deleted brand products (active, inactive, available, unavailable).
- **Eligible for apply:** lines with valid `base_price`, positive computed `new_base_price`, no `original_price` discount conflict.

## Calculation

- Mode operational in this release: **`percent` only** (fixed amount exists in DB enum/service math but API rejects non-percent).
- Percent applies to **`base_price` only** (not `original_price`).
- Rounding: `Decimal` quantized to `0.01` with `ROUND_HALF_UP` (`_quantize_money`).
- NULL `base_price`: line `skipped` / `missing_base_price` — never auto-priced.
- Zero/negative result: `conflict` / `non_positive_result`.

## Discount conflict

- If `new_base >= original_price` (and original > 0): `conflict` / `new_base_price_invalidates_discount`.
- **`original_price` is never auto-adjusted.**

## Safety

- `BRAND_BULK_PRICE_APPLY_ENABLED` default **False** — apply returns 403 until ops enable.
- Apply requires super-admin + step-up + optional idempotency key.
- Drift: catalog fingerprint + per-line base/original mismatch → 409, no partial apply.

## Deferred (Owner gate)

- **Fixed amount** UI/API: intentionally disabled in Admin RC; backend `FIXED` mode remains for future phase.
