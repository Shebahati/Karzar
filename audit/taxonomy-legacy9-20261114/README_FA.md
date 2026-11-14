# KARZAR — Issue #354 / Legacy 9: one-PR taxonomy resolution review (2026-11-14)

**DRAFT / NO PRODUCTION APPLY.** This PR closes the *inventory and classification-plan* scope, not the production migration or owner-approval gates. Snapshot was exported GET/SELECT-only from the live `karzar_staging` database on **2026-11-12**. Every row must be reconciled again before any database write.

## Scope and invariants

- **1,385 unique non-deleted, active product IDs** (nine source categories: 47=41; 55=165; 116=571; 117=40; 125=199; 156=27; 158=196; 160=66; 164=80). Snapshot reports **996 sellable**.
- `locked_sku_decisions_1385.csv` has exactly one immutable decision row per product; locks `product_id`, `sku`, `source_category_id`, and UTF-8 `name_sha256`.
- No new ID is invented: new categories are identified only by proposed *codes*. Category IDs are allocated **only after** explicit schema/SEO/owner approvals.
- Current checkout, prices, stock, visibility, brand, SKU, type and product names **must not** change from a classification migration.
- `KEEP` and `KEEP_REVIEW` are **not migrations**. `HOLD` and `HOLD_POLICY` are **no-write**. `MOVE_*_REVIEW` is a proposal, **not an approval to write**.
- **Zero production DDL/DML** from this PR. No GitHub Actions required.

## Verified product-level decisions

| Decision | Number | Meaning |
|---|---:|---|
| `KEEP` | 377 | Existing category has suitable buyer meaning |
| `KEEP_REVIEW` | 2 | COR205P/COR305P externally identified as core-drilling machines; photo verification remains |
| `MOVE_EXISTING_REVIEW` | 20 | Destination is an actual existing category ID |
| `MOVE_NEW_REVIEW` | 357 | Specific new category code proposed, gated |
| `HOLD` | 367 | OEM/subtype/accessory identity insufficient |
| `HOLD_POLICY` | 262 | Legacy hand/woodworking catalog scope decision conflicts with current keep-products-visible goal |
| **TOTAL** | **1,385** | No dropped or duplicated ID |

### Minimal category proposals (not old 22-category sketch)

- **CORE**: `CUT_ANNULAR` (187, under category 5), `TOOL_DRILL_CHUCK` (141, under 1), `TOOL_DRILL_ARBOR` (24, under 1). Counts include item-specific matches, not bulk family-wide guesses.
- **CONDITIONAL**: `CUT_COUNTERSINK` (2, under 5); `CUT_SPOT_DRILL` (1, under 5); `IND_CLEANER` (2, under 154). The owner must confirm whether tiny leaves are preferable to an accurately named broader buyer-facing leaf.
- **POLICY_BLOCKED** (no moves authorized): `PNEUMATIC_TOOLS` (157 candidates inside existing category 158) and `WOOD_ROUTER` (27 inside 160); possible future scope-specific categories, **not** part of the 357.
- Category 55 (Helicoil, 165 products) is already the right category: no split required. Category 164 (tapping-machine accessories, 80) already serves its purpose. Existing category 117 (four-jaw, 40) stays.
- Category 125 has **187 annular cutters** misplaced in machines; **10 clear core drill machines plus 2 retailer-identified COR models** should stay.
- Category 116 holds **misidentified parts in earlier draft**: seven *complete* shank-type drill chucks are **not arbors**. Standalone Morse/drill-chuck arbors and complete drill chucks must be separate. Five clearly titled K12 four-jaw chucks in category 116 should move to existing category 117; ambiguous CHUMPOWER numbers are explicitly HOLD unless supported by OEM-family documentation.
- Category 156 should be retitled only after SEO review to reflect oils, coolants and metalworking additives; **two industrial cleaners** are new-leaf candidates.

## Evidentiary scope

The previously produced 2026-11-12 file `KARZAR_LEGACY_9_ALL_1385_DECISIONS.csv` had 22 proposed leaves and 732 proposed moves. It **must not be applied**. This revised manifest removes unnecessary Helicoil / tapping accessories splits and corrects product-level false-positive classifications.

No verified `manufacturer_code` and no assigned engineering `product_type_code` were present for any of the 1,385 rows in the 2026-11-12 export. A catalogue code appearing in the SKU alone must not be mistaken for verified `products.manufacturer_code`.

Sources supporting selected **family/model-level**, not blanket SKU-level, decisions:
- CHUMPOWER drill chuck OEM: https://www.chumpowerchuck.com/en/products_sub_Drill-Chuck.html
- Selected CHUMPOWER `1262401`-family code crosswalk: https://www.maykhoanban.com.vn/bau-kep-khoan-chumpower-duoi-chuan-mt.html
- COR205P / COR305P drilling-machine retailer listing: https://drill-magnet.com/product-category/diamond-core-drilling/
- SANOU manufacturer context: https://en.sanouchuck.com/product.aspx?type=2

## Migration contract to close the issue safely

1. Run `scripts/catalog_target/legacy9_locked_preflight.py` on a **fresh production read-only export**. It must fail if any expected product ID, SKU, category, name hash, category identity or active-state differs. Capturing *exact* required columns is documented in the script CLI.
2. For all 367 `HOLD` products, reconcile manufacturer-level product type against OEM PDF/real product image, attaching SKU-to-source evidence and recording the exact target. No mass "Chumpower => drill chuck" rule.
3. Owner resolves **TX-OWNER-001** policy for 262 products; do not catalogue-exit or deactivate anything by default. Make an explicit decision on broader buyer navigation (seven-domain lock vs including workshop/woodworking).
4. Approve or reject the six CORE/CONDITIONAL new leaves; validate unique slug, `parent_id`, depth <= 3, URL/redirect/canonical, and unchanged product SEO slugs.
5. Build an **approved-only** transaction manifest with explicit target IDs, old `category_id`, SKU and name hash, precise row count, audit `product_change_logs`, snapshot/rollback receipts; fail closed on any drift.
6. Test PR code and storefront links locally (GH Actions unavailable). Separate `validate-only`, then an explicit owner-authorized production APPLY. After apply reconcile 1,385/1,385 rows and sellable flags; preserve historical 301 URLs.
7. Remove legacy navigation affordances **only after** all nine categories are resolved; never suppress existing product visibility in the meantime.

## Current non-goals

No production changes in this PR. No guessed `product_type_id`; no price or availability changes; no broad `UPDATE products SET category_id ... WHERE category_id IN (...)`; no category deletion; no redirects applied; no automatic merge/deploy.
