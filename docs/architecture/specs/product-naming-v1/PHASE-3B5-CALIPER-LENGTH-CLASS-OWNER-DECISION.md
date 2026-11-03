# Phase 3B5 — Persian buyer-facing caliper length class (owner wording decision)

**Status: PROPOSED DESIGN + OPT-IN REVIEW PREVIEW / NO APPLY / NOT v1 REPLACEMENT**
**Date:** 2026-11-03
**Owner wording decision:** Prefer **«۳۰ سانتی‌متری»**, with the proper Persian ZWNJ, to «۳۰ سانت» or «۳۰ سانتی متری» in a buyer-facing product title when the nominal measuring class is corroborated.
**Affected surface:** Proposed successor rule (pilot id `karzar_product_naming_v1_1_length_class_proposal`) for verified caliper subtypes; historical `karzar_product_naming_v1` remains frozen.
**Related:** `docs/architecture/specs/SPEC-product-naming-standard-v1.md`; Phase 2F actual APPLY evidence; Issue #577. Independent of Phase 3B3A/3B4 Product Type reassignment.

## Why a new version?

- Existing v1 grammar places buyer-critical `measurement_range` **after** brand + native OEM `کد`, normally one variant. The owner selected a buyer-friendly centimeter adjective in addition to the technical range.
- That changes the grammar, variant count and display-digit policy, so do NOT quietly edit v1 output and recalculate the 47 already-applied v1 products. Do not modify historical Phase 2F audit files.
- The decision is about a **wording preference**, not proven comparative SEO search volume. No reliable Iran keyword-volume/GSC comparison was obtained; do not claim this phrasing ranks better.
- `سانتی‌متری` describes a conventional *measuring capacity class*, **NOT the physical length of the caliper body**. Never label physical dimensions by conflating them with range.

## Proposed pilot title

Product ID 1833, native OEM code `1178-300`, Product Type `INTERNAL_GROOVE_CALIPER`:

- **Previously applied v1 title (historical evidence):** «کولیس دیجیتال شیار داخلی اینسایز کد 1178-300، 25–300 میلی‌متر»
- **Review-only v1.1 proposal:** «کولیس دیجیتال شیار داخلی ۳۰ سانتی‌متری اینسایز کد 1178-300، ۲۵–۳۰۰ میلی‌متر»
- **Complementary description, not stuffed into title:** «کولیس داخل‌سنج دیجیتال ۳۰ سانت ...»

The v1 title was applied to live product 1833 in Phase 2F. This file neither re-applies nor updates it.

## Strict proof and safety rules

1. Exact, approved narrow Product Type (initial pilot: `INTERNAL_GROOVE_CALIPER`). No generic `GEN_CALIPER` and no guessing subtypes from legacy titles.
2. Authoritatively verified native `manufacturer_code` preserved byte-for-byte in order and punctuation. In particular `1178-300` MUST NOT become `300-1178`.
3. Approved Persian PT phrase and brand display, without dumping bilingual `INSIZE | اینسایز`.
4. Published and governed measurement range (min and max in millimeters), not a heuristic value parsed from a legacy product name or stock import.
5. Independently governed **nominal centimeter class** and traceable source/evidence ID. Do not infer `۳۰` from `300` suffix or from range max. For this strict 3B5 pilot, also require `length_class_cm × 10 == range_max_mm` as a consistency check, not as proof of the class.
6. Class numeral and technical-range numerals in this proposed v1.1 display use Persian digits; OEM manufacturer identifier retains OEM-native Latin representation. The single token `سانتی‌متری` uses a ZWNJ between «سانتی» and «متری».
7. Default title layout for eligible calipers only: `{approved type} {verified class} سانتی‌متری {brand fa} کد {exact OEM}، {published min}–{published max} میلی‌متر`.
8. This calibrated, redundant-looking two-attribute exception (buyer class + precise range) is NOT a universal policy for all product families. Scope extension requires a separate versioned profile and proof.
9. A preview may be returned as `REVIEW_REQUIRED`; it is never marked `RENAME_SAFE` from this function. Missing or contradictory proof must yield `HOLD` with no proposed name.
10. No auto update of `products.name`, `meta_title`, SEO description, slug, Product Type, knowledge Facts, images, price, stock or Hesabfa. Explicit, exact-ID Owner authorization and prestate reconciliation are required for any future APPLY.

## Implemented review-only preview

- Pure module `app/domain/product_naming_v11_length_class.py` is **not** imported or invoked by the v1 engine, an API endpoint, admin save, job, importer or deploy step.
- Independent unit tests in `tests/test_product_naming_v11_length_class.py` cover native OEM code order, evidence missing, class/range conflict, invalid dimensions, PT governance and original v1 version preservation.
- The preview's `length_class_source_governed=True` flag is a **caller-supplied assertion**; it is NOT a database authority validator and cannot be used as independent evidence of governance. Future orchestration must derive it from a separately approved source registry and freeze a checksum.

## Required gates for the first real 25–50-product pilot

- Fresh live READ ONLY census of sellable products, with ID/brand/PT/Facts/verified OEM/snapshot; no source from stale historical lists can silently substitute.
- Evidence per SKU proving that marketed centimeter class is accurate. Non-standard caliper types and unresolved families HOLD.
- Owner review of before/after title, product snippet preview, duplicate title risk, bounded display length, meta_title fallback behavior and SEO impact. Preserve already applied Phase 2F names until specifically approved.
- Dedicated staging rehearsal, version lock, replay guard and post-apply verification only after approval.
- Observe Google Search Console queries/clicks/impressions/CTR by landing page as monitoring, not as proof that one isolated unit wording causes rank changes.

**STOP POINT: DESIGN / PURE PREVIEW ONLY. NO DEPLOY / NO APPLY.**
