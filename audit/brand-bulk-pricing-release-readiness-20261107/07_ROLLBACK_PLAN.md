# 07 — Rollback plan

## Admin UI

1. Redeploy previous known-good admin image (pre-RC digest/tag from ops inventory).
2. No database rollback required for this RC (no schema change).

## If merged backend + admin together accidentally

- Revert git revert commit on `main` or redeploy prior API image; operations table data is append-only — rolled-back UI does not delete history rows.

## Apply incidents

- **No automatic undo.** Use audit/history + manual `base_price` restore from `record_product_change` / operation lines if apply was ever enabled (out of this RC scope).
