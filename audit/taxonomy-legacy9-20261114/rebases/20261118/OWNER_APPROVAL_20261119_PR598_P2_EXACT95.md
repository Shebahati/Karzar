# PR598 Phase 2 — owner approval for precisely 95 category moves (2026-11-19)

**Owner approval:** «انتقال دسته‌بندی فقط ۹۵ محصول مشخص‌شده در فایل PR598_HOLD182_P1_95_CANDIDATES_NO_APPLY.csv به چهار دستهٔ مقصد پیشنهادی را تأیید می‌کنم، مشروط به تطابق دقیق با دیتابیس زنده، تهیه پشتیبان و کنترل ایمنی تراکنش. هیچ محصول دیگری تغییر نکند، هیچ Merge یا Deploy انجام نشود.»

**Scope:** exactly 95 distinct product IDs in the owner-specified CSV, SHA256
`10e72e57c13e34707f082f9dcf522ec18d3a4fcc2c957ad54605fbbd9c601532`.
Other 87 pending CSV, SHA256
`8bf17809391f1029ba620eb6f1017954607708fb02b8224277ace19a495c4eee`, **MUST REMAIN UNCHANGED**.

| Current category | Destination slug | Destination name | Approved moves |
|---|---|---|---:|
| 116 | drill-chucks | سه‌نظام مته و دریل | 49 |
| 125 | annular-cutters | گردبر مگنت (Annular Cutter) | 40 |
| 116 | drill-chuck-arbors | دنباله و آربور سه‌نظام مته | 5 |
| 156 | industrial-cleaners | شوینده و پاک‌کننده صنعتی | 1 |

Only `products.category_id` and the automatic `updated_at` trigger may change on the 95 exact targets. Write exactly 95 per-product audit logs. Check every affected product's id, sku, full name SHA256, previous category and not-deleted status. Verify target category names, slugs and parent IDs are still correct; confirm 87 protected products retain original identities/categories; protect every other product from trigger side effects. Create a new backup prior to the single-use production transaction; verify all Postgres gates and rollback on failure. No physical deletions, pricing changes, activation changes, product creation, category creation or category deletion.

**Separate operations expressly prohibited:** Merge PR598, Deploy, other catalog changes, moving 87 pending products, running previous phase 1 SQL again, execution without sandbox/preflight/backup, repeated production apply after uncertain outcome.

**Owner approval permits this controlled exact-95 category migration; it does not imply an already executed change.**
Status: **OWNER APPROVED — PRODUCTION APPLY NOT YET EXECUTED**.
