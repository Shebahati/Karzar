# PR598 Phase 5 — Owner-approved exact 20 category moves, 1 new category (2026-11-20)

**Explicit owner authorization:** «تأیید می‌کنم: فقط ۲۰ انتقال پیشنهادی در فایل PR598_FINAL50_OWNER_DECISION_WORKBOOK.xlsx، شامل ایجاد یک دستهٔ ست مته، با کنترل دقیق دیتابیس زنده، آزمون ایزوله، پشتیبان تازه و یک تراکنش انجام شود. ۱۴ محصول KEEP بدون تغییر بمانند و ۱۶ محصول مبهم تا احراز فنی جابه‌جا نشوند. هیچ Merge یا Deploy انجام نشود.»

**Source workbook SHA256:** `0a85ebd60094d3ef1c17f5a1ba743eda97c6b6f2f8bc408028e487bb8406a0ee`. The 20 approved rows of its «انتقال ۲۰» sheet match the exact CSV row-by-row by ID, SKU, name, current category, decision and target.

**Pinned source artifacts:**
- Original protected 50 from completed P4: `026badbfbf095b22cc0c18976728e66ee3e036cf2356ae2e0212979835283029` (50)
- Approved 20: `e36da85e0609418dbbbb44ddb67fd41a20a273e90e1e60fa76871c578d67536c`
- KEEP 14: `b47287a3c660aceab98fcc216959ccb71eff5f6541caad1cac2a4841d574ffb1`
- Technical HOLD 16: `812e37ce2649186a23bad48afcfdedd3dc02b1ef4d06a645896ebdcfa3e1575a`

**Only permitted transfers (total 20):**
- 13 carbide/end mill family products: current category 47 → existing parent category 4 «ابزار انگشتی», without assuming the detailed tip form.
- 4 ZPS drill-bit sets: current category 47 → newly created `ست مته صنعتی`, slug `industrial-drill-bit-sets`, parent category 5 «مته».
- 1 general ZPS drill: current category 47 → category 5 «مته».
- 1 Chumpower tap holder: current category 116 → existing category slug `tapping-holders` («قلاویزگیر کامل», parent 1).
- 1 SAN OU/RÖHM automatic drill chuck: current category 116 → existing category slug `drill-chucks` («سه‌نظام مته و دریل», parent 1).

**Strong release gates:** exact pinned CSV, exact live ID/SKU/name-SHA/source category for 20, exact live ID/SKU/name-SHA/source category for 30 protected products, all existing categories validated, new slug/name absent, unique audit reason not previously used, real PG16 network-none negative-trigger rollback plus successful apply/postcheck/replay-block, fresh full verified backup, one transaction with restricted product fields (category_id plus automatic updated_at only), exactly 20 audit logs. Full snapshots prevent changes to unrelated products and existing categories. Unique single-attempt marker before Production write. **If any gate fails stop; never blind retry.**

**No** changes to product prices, availability, activation, names or deleted_at. No product deletion. No edits to the 14 KEEP or 16 technical HOLD. **No Merge, no Deploy**, no execution of prior phases. Production execution remains contingent upon live gates and must be verified from logs; this approval record is not evidence of execution.
