# 06 — Release plan (Admin RC)

## Preconditions (Owner)

1. Merge approved PR to `main`.
2. Confirm backend already on `main` includes BBP API (no new migration in this PR).
3. **Do not** set `BRAND_BULK_PRICE_APPLY_ENABLED=1` until separate ops approval.

## Admin panel only

1. Build admin image from merge SHA (`frontend/admin-panel` `npm run build` in CI).
2. Deploy `karzar_admin` (or documented admin service) — **no API redeploy required** for this PR unless backend fields are absent on server (add optional fields are backward compatible).
3. Smoke on staging/VPS:
   - `/catalog/brand-bulk-pricing` loads
   - Preview returns lines + counts
   - Confirm creates operation
   - Apply returns **403** while flag off (expected)

## Backend coupling

- If production API predates this PR, UI degrades gracefully (`product_name`, inactive/unavailable counts optional).

## Post-deploy

- Owner validates checklist `08_OWNER_ACCEPTANCE_CHECKLIST.md`.
