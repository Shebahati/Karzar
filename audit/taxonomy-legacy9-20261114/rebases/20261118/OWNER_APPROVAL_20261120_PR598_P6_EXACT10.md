# PR598 Phase 6 — exact-10 owner-approved category migration (2026-11-20)

**Owner's verbatim approval:** «تأیید می‌کنم: ۱۰ انتقال پیشنهادی دقیقاً مطابق فایل PR598_P6_FINAL16_DECISION_REVIEW_NO_APPLY.xlsx با کنترل دیتابیس زنده، آزمون ایزوله، پشتیبان تازه و تراکنش کنترل‌شده آماده و اجرا شوند. ۶ محصول AST POWER بدون تغییر باقی بمانند. هیچ تغییر نام، قیمت، موجودی، Merge یا Deploy انجام نشود.»

This authorization **does not include** any name, brand, specifications, price, inventory/availability, active-status, deletion, existing-category mutation, category creation, Merge, or Deploy. Approval only covers category_id updates on these ten product IDs and corresponding exactly ten category audit logs; automatic updated_at may change.

## Frozen input lineage

The user-approved workbook `PR598_P6_FINAL16_DECISION_REVIEW_NO_APPLY.xlsx` has SHA256 `e4ef0fde9b668cd5af8377d44f8f88aabd9a52f545b443a7dcf4334e9652347d`. The `MOVE10` and `KEEP6` worksheet values were programmatically cross-compared against frozen CSVs, row-by-row.

- `ORIGINAL_TECHNICAL_16.csv` SHA256 `812e37ce2649186a23bad48afcfdedd3dc02b1ef4d06a645896ebdcfa3e1575a` (P5 protected 16, all original category_id=116).
- `APPROVED_10.csv` SHA256 `759520e673a45f74c16d14ab00e3f0b6155f0a31247d81b342ae4143ff7f5d3d` (identical to workbook `MOVE10`).
- `PROTECTED_AST_6.csv` SHA256 `7a2f55279121377dc58201789b554befc546e1b4b243046f20bca70002c89721` (identical to workbook `KEEP6`).

## EXACT category changes from existing source category 116

| Product IDs | Destination | Count |
|---|---|---:|
| 2869 | existing category ID 114 «گیرشی تراش منوال و CNC» | 1 |
| 2874,2875 | existing slug `lathe-chuck-spare-parts` «قطعات یدکی سه‌نظام تراش» (parent 114) | 2 |
| 2877,4246,6404,6486,7101 | existing category ID 1 «ابزارگیر» | 5 |
| 4421 | existing category ID 120 «کلاهک تبدیل مورس» | 1 |
| 6523 | existing category ID 154 «لوازم جانبی صنعتی» | 1 |

**Protected six AST POWER IDs:** 7094,7095,7096,7097,7098,7099. No change whatsoever to these records.

## Execution guardrail

- Static pinned manifest, category-name/parent/slug checks; exact live IDs/SKUs/name hashes/source category; idempotent reason gate.
- Real network-isolated PostgreSQL 16 negative-trigger/rollback plus positive/commit/postcheck/replay-block tests BEFORE any Production access or write.
- Fresh read-only Production preflight, full pg_dump custom-format backup and pg_restore --list validation BEFORE any write.
- Single-use attempt marker before Production SQL streaming; one serializable transaction; full other-product and all-category snapshot protection; all ten rows only category_id + automatic updated_at; exactly ten audit logs; independent read-only postcheck. Failure requires manual investigation and **no blind retry**.
- **No merge, no deploy.** Packaging/approval is not evidence of a Production change. Live success must be separately proven by transaction and postcheck output.

Naming anomalies such as `BA90103020018A` (catalog lists spray nozzle, currently misnamed drill chuck) and `C42-MT1` (Morse arbor rather than chuck) are preserved for separate future owner approval; **do not update names in this category-only operation.**
