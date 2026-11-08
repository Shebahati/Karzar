# 02 — Implementation report

## Backend

| File | Change |
|------|--------|
| `app/schemas/brand_bulk_pricing.py` | Optional `product_name` on preview line; `inactive_count` / `unavailable_count` on preview response |
| `app/services/brand_bulk_pricing_service.py` | Populate name + counts in `preview()` |
| `openapi/v1.json` | Regenerated from `app.openapi()` (gate PASS) |
| `docs/API_CHANGELOG.md` | Minor changelog entry |

**No apply-scope change.** Counts are informational.

## Frontend (Admin V2)

| File | Change |
|------|--------|
| `page.tsx` | Percent-only UI; validation; stale-preview guards; pagination (50); summary card; full table; CSV export; improved errors |
| `brand-bulk-pricing-utils.ts` | Validation, money sums (bigint cents), CSV helper |
| `types/brand-bulk-pricing.ts` | `mode` = `percent` only; new optional response fields |
| `brand-bulk-pricing-utils.test.ts` | Vitest (5 tests) |

## Out of scope (documented)

- Fixed-amount operational support
- Production apply flag enablement
- Operation detail drill-down UI (GET detail exists; list history retained)
