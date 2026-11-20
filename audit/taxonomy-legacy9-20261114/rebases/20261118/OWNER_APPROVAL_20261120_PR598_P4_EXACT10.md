# PR598 Phase 4 — owner approval for exactly ten Morse taper reduction-sleeve reclassifications

**Owner approval date:** 2026-11-20.

The owner explicitly replied «تایید» to the immediately preceding proposal:

> Transfer **only product IDs 4411 through 4420** (ten SAN OU drill taper sleeves) from source category **116** (سه نظام و لوازم جانبی) to existing category **120** (کلاهک تبدیل مورس), subject to exact live-DB validation, fresh backup, and safe transaction controls. **Product 4421 and 49 other pending products remain untouched. No Merge or Deploy.**

### Pinned input lineage

- `ORIGINAL_PENDING_60.csv`: SHA256 `1b3d54c68fb91742b729d88dd73f7b1f6681043d548f284a703122c61da1957c` — unchanged exact protected-60 input of completed Phase 3.
- `APPROVED_10.csv`: SHA256 `8f103877fe733965b718573a1ef9f9e0b145db8cd4d9c7c739ebbcc0dbcd498d` — 4411–4420, each previously HOLD in category 116.
- `PROTECTED_50.csv`: SHA256 `026badbfbf095b22cc0c18976728e66ee3e036cf2356ae2e0212979835283029` — all other rows, **including ID 4421**.

### Implementation boundaries

1. Reclassify exactly ten current non-deleted products after checking numeric ID, SKU, name SHA256 and category 116. Destination category 120 must have the expected name and parent 114, and 114/116 must have the expected category identities.
2. Update only `products.category_id`, allowing only the existing `updated_at` trigger side effect. No other product columns, no change to the other 50 held products or any other products, and no category modifications.
3. Exactly ten per-product category audit logs with a unique reason; explicit replay guard.
4. Execute only after isolated PostgreSQL 16 negative (unexpected base_price trigger mutation must roll back) and positive/replay tests, read-only live identity gate, validated full fresh database backup, and one-time guarded serializable transaction. Any failure stops; never blind retry.
5. **Prohibited:** hard deletion, product activation, prices, name corrections, creation or deletion of categories, previous release replays, Merge, Deploy.

**Status at approval recording:** owner-approved scope documented; **Production not yet executed**. No rollback approval conferred.
