# PR598 Phase 3 — owner-approved exact-27 category migration (2026-11-20)

**Owner reply:** «تایید» to the explicit proposal to **create category «قطعات یدکی سه‌نظام تراش» and transfer 24 corresponding products, plus transfer 3 drill chuck keys to their existing accessory category.** The approval does not cover any other product, Merge or Deploy.

**Source of truth:** 87-row pending review file `PR598_HOLD182_PENDING_87_NO_APPLY.csv` (SHA256 `8bf17809391f1029ba620eb6f1017954607708fb02b8224277ace19a495c4eee`). The 27 exact rows extracted and separately frozen:
- `APPROVED_27.csv` SHA256 `d906d03d39c63c02b0ddf5e0f4ceff3d434cc9167c9f853273d44313f0266870`.
- `PROTECTED_60.csv` SHA256 `1b3d54c68fb91742b729d88dd73f7b1f6681043d548f284a703122c61da1957c`.

**Target 1:** 24 rows: new category `قطعات یدکی سه‌نظام تراش` (`lathe-chuck-spare-parts`), parent `114` («گیرشی تراش منوال و CNC»). The new category is a documented previously optional proposal (`OEM_LATHE_CHUCK_SPARES`) in the PR598 ledger; it was **not** created in the 17-category Phase 1.

**Target 2:** 3 rows: existing category `آچار و فک سه‌نظام مته` (`drill-chuck-accessories`), parent `1`. All 27 original source category IDs are `116`.

**Explicitly excluded:** 60 other frozen HOLD rows. The completed Phase 1 (542), Phase 2 (95), and TX-OWNER-001 catalog exit (262) must not be replayed.

**Production authorization:** yes, limited to these 27 identity-verified product category moves and creation of exactly one category, after fresh read-only preflight, isolated Postgres 16 negative and positive tests, fresh validated backup and single guarded transaction. The transaction may change only product `category_id`, automatic `updated_at`, and insert exact 27 change logs; no pricing/availability/activation/name changes. No hard deletes. Idempotency gate blocks replay.

**Current operation:** DOCUMENTED APPROVAL; no execution claimed. **NO Merge, NO Deploy.**
