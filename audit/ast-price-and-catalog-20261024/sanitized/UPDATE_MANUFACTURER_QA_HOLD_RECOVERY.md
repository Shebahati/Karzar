# UPDATE manufacturer-identity QA hold cohort (623)

- Cohort CSV: `sanitized/UPDATE_MANUFACTURER_QA_HOLD_COHORT.csv`
- SHA256: `0943067f6cd954f165d1fb8f378da68c15402eba73de56f93e2a89e4b165e740`
- Ledger binding: `353ffebe948ed8c6e60db1cc9447805a2967af0b3b3cfb8b829a491be80d7003`

## Recovery

1. Resolve manufacturer identity per row (not supplier-only).
2. Clear `QA_MANUFACTURER_IDENTITY_REVIEW` in ledger with auditable evidence.
3. Re-run `rebuild_verified_update_cohort()`; regenerate master/canary hashes if membership changes.

## Scope honesty

Apply master (1083 rows) uses pdftotext SKU-line Rial checks in UPDATE_SOURCE_VERIFICATION_REGISTRY; that is not human independent visual QA for the full UPDATE ledger (1705 ledger rows still carry visual QA flags).
