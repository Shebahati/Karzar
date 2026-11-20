# Owner decision — TX-OWNER-001, 262 catalog exits (2026-11-19)

**Owner instruction (quoted):** «۱۹۶ محصول ابزار دستی عمومی و ۶۶ محصول ابزار چوبی — این محصولات باید حذف شوند.»

**Approved disposition:** `CATALOG_EXIT` for all **262** scoped products, corresponding to live non-deleted direct-category products in:
- category `158` — `ابزار دستی عمومی`: **196**
- category `160` — `ابزار آلات چوبی`: **66**

This is an explicit new owner-level category-scope disposition for these two cohorts, superseding earlier review-only holds for purposes of preparing a catalog-exit plan. **It does not authorize deletion or reclassification of other products, nor does it authorize deleting category rows or the parent nodes 157/159.** Historical technical-exception suggestions are not independent permissions to preserve/rehome any of the 262, but live identity must still be validated before any execution.

**Safe implementation proposed (not yet executed):** soft delete using `products.deleted_at`, `products.is_active=false`, `products.is_available=false`, and per-product audit logs, preserving order items, images, inventory history and the original product row. This implements removal from the public catalog rather than physical row deletion. Physical deletion, cascades, and irreversible loss of history are **NOT** authorized by this interpretation.

**Required separate release gates before Production:** exact 262 IDs, category/SKU/name-hash match against a fresh read-only observation, no unreviewed products in categories 158/160, database identity, backup, single guarded transaction with on-error rollback and post-check; an apply attempt must be single-use. Earlier PR598 migration approval and its SQL must not be reused for the catalog exit.

**Status:** OWNER DISPOSITION DOCUMENTED; PRODUCTION SOFT DELETE **NOT APPLIED**. PR598 stays unmerged/undeployed. Other 182 remaining HOLD products are a separate workstream.
