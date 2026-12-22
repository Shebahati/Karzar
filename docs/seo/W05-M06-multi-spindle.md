# SEO W05 M06 — multi-spindle duplicate category (#719)

## Approved code scope (2026-12-21)

Owner approved preparation of the category consolidation and isolated PR. This is **not** approval to merge, deploy, execute production SQL or delete products. No paid JetSEO tools were used.

Evidence from the read-only production audit:
- category 161: `مولتی-اسپیندل`, parent 9, no directly assigned products, single child 162;
- category 162: `مولتی-اسپیندل-2`, parent 161, 57 unique active/non-deleted products, no children;
- the first two pages of both hubs showed identical product IDs; both had identical titles and self canonicals;
- product identity checksum (ordered id:sku) `222d5a022567c1ad66122121f3693163`.

Current code accepts L2 and L3 selectable leaves (app/utils/category_depth.py). Preserve ID 162 and all product fields, including category_id; the final public slug is `مولتی-اسپیندل`. The separately reviewed database phase will move 162 directly under 9, free the unique name/slug of 161 within one guarded transaction, and retire 161.

The prior Route B2 audit is historical proposed design with no APPLY authority. Preserve the frozen audit files and semantic manifest unchanged. This explicit issue revises the **runtime** phase-1 buyer navigation plan from 109 to 108 real category links; the retired family code must not be used by a future regenerated plan without fresh review.

## Code compatibility and release order

1. Run Storefront lint/typecheck/unit/build and relevant local browser tests; run importer regression tests. No production writes. Rehearse data migration and rollback on a restored, isolated PostgreSQL copy; never run the legacy importer against production as part of this issue.
2. Confirm current live structure matches the captured identity exactly, including foreign references, metadata, children, root groups, product full-row checksums and no concurrent catalog/import writes. Back up the data and test restore. Review any cache, admin search and integration dependencies. Separately authorize the DB phase.
3. Deploy redirect-capable Storefront **before** the separately authorized atomic DB change. In the interim, the old parent remains the populated canonical hub, the alias issues 301 with query preserved, and the sitemap and buyer navigation use canonical URL only. Other raw links/breadcrumbs that still read the old live taxonomy can temporarily redirect until the DB phase is complete; do not claim complete migration yet. Freeze legacy importer runs through the transition (the patched importer resolves either exact shape, and refuses missing/drifted multi-spindle categories rather than creating duplicate levels).
4. Perform only the explicitly approved, guarded category transition; do not change any product fields. Verify 162 is a selectable L2 leaf with canonical slug, 161 absent, all 57 full product rows unchanged, no orphaned FK/JSON references. Recheck API and cache refresh; if the DB transaction is rolled back, old taxonomy remains routable with the code phase.
5. Verify the canonical URL and valid pages 2/3 are 200 with correct self-canonical, aliases preserve query in one 301, out-of-range pages remain 404, sitemap has exactly one canonical hub, buyer menu contains one 162 link, PDP breadcrumbs resolve directly, product sets unchanged. Check all other category sitemap URLs. Leave categories 159/160 untouched.

Not done in this PR: production data transition, data rollback rehearsal, cache invalidation, deployment or live post-change validation. Do not mark the issue Done on merge.
