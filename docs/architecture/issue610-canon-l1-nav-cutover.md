# Issue #610 — Canon D1 L1 megamenu cutover gates

**Status:** DRAFT IMPLEMENTATION, NOT RELEASE APPROVAL
**Authority:** Accepted `SPEC-industrial-taxonomy-model.md` §1.3 / §9; D1
**Dependencies:** #606; PRs #607, #608, #609; this draft #611

## What changes

- `MegamenuNavGroup` is the **only persisted presentation-group source**. Each group's ordered `root_category_ids` refers only to existing L1 Commerce Categories, validated by the existing FastAPI Admin endpoint.
- All deeper links come **only** from the real `GET /categories/tree`, with real ID/name/slug/parent relationships; flags `megamenu_hidden` and `megamenu_as_leaf` apply.
- Admin `/cms/nav-groups` is restored using the previously shipped but unreachable `NavGroupsEditor`. Existing `/catalog/categories` still manages real Category entities.
- Public `GET /nav-groups/` now includes backward-compatible `configured` and `disabled_root_category_ids` fields, distinguishing no saved configuration, all-disabled configuration, and roots that must not reappear as singleton buyer groups after their Admin group is disabled.
- Storefront consumption across desktop MegaMenu, mobile-home categories, desktop-home CategoryGrid, and Catalog RootCategoryCarousel is **gated OFF** until verified. No category/product/URL/SEO migration is performed.

## Release feature gate

`NEXT_PUBLIC_CANON_L1_NAV_ENABLED=true` **at Storefront build time** enables the canonical published model. Default (unset/false) retains the existing seven-group frozen presentation, without an extra client request. This flag is temporary migration protection, not a competing taxonomy source.

**Important:** do not enable on Production until the owner's cutover approval has reviewed the read-only diff and UX differences. Once ON, later Admin group edits take effect through published API reads and client React Query cache refresh, not future Storefront rebuilds.

## PR614 homepage preservation gate (owner approved)

The under-hero `MobileCategorySection`/`CategoryGrid` was intentionally removed from the live homepage via PR614 (merge `05170fb2325129c09167ab4b6e61eb6c10d83e48`). This branch must not restore either hardcoded section when integrated with `main`. PR607, if merged, must initialize legacy `categories` as disabled in **both** Admin and Storefront; only deliberate Admin publication may enable it. Keep the Hero and PR602 shared home-layout mount unchanged. Browser smoke must assert absence of both under-hero grids by default, while category navigation and catalog links still work.

## Mandatory local gates (none claimed as passed)

1. On a clean, isolated worktree pinned to this PR's SHA, install dependencies from the project lockfiles (Next **16.4.6**). Never accept a successful build with Next 16.4.3 as the locked-build gate.
2. Both apps: lint, TypeScript typecheck, targeted and full vitest, `next build --webpack` and a separately documented Turbopack test if possible. Backend: `pytest tests/test_nav_groups.py tests/test_nav_groups_public_config_schema.py tests/test_issue610_nav_parity_readonly.py`.
3. Browser: Admin login (authorized local auth) → group L1 selection/edit → PUT `/cms/nav-groups` → readback GET → public GET → desktop, mobile, home, catalog. Distinguish 30s query cache from a missing publication.
4. Verify the old `buyer_group=KZ.CAT.BUYER_*` links: where one unambiguous new group exists, map presentation only; otherwise keep full catalog browse, never invent a category filter or redirect to a wrong category.
5. Check no category slug changes, unchanged SEO category route destinations, no duplicate links/IDs, preserved 19 PR598 new leaves and 7 retained legacy categories.
6. Check all deliberate error modes: no category-tree network, public API 503, unconfigured saved groups, every group disabled, stale published L1 ID, non-L1 or duplicate IDs, empty root. Error must not be reported as “0 products.”

## Production READ-ONLY preflight

Run from a checked-out copy of the PR against the public API:

```bash
python3 scripts/issue610_nav_parity_readonly.py \
  --out /tmp/karzar-issue610-parity-readonly.json
```

The report compares the original 109-link frozen plan, the 7 retained legacy IDs and exact-matched 19 PR598 leaves with live Commerce roots and public persisted L1 groups. If the API predates the new `configured` field, the report marks publication status *unknown*, not disabled.

The parity output resolves old `KZ.CAT.BUYER_*` presentation keys to the new API slugs **only where the normalized group display label has one unique match**. Review `confirmed_group_identity_crosswalk`, `unresolved_old_group_identities`, and `unresolved_link_identity_count`; `group_changed: null` is **unknown**, not a movement or a pass. Intentionally disabled roots are excluded from fallback singleton groups. Never treat differing string namespaces alone as a category move.

**Owner/architecture review requirement:** one L1 root cannot simultaneously belong to two buyer groups; the frozen plan may have distributed descendants differently. Do **not** introduce arbitrary child mappings to imitate the old layout. Present the complete old/new group-placement diff and get an explicit UX cutover decision.

## Safe staged release and rollback

- Keep current Production untouched until tests and owner approval.
- Capture Admin `GET /cms/nav-groups` and Public GET responses read-only, and save exact current Storefront image + shared-host PR602 home-layout mount configuration.
- Deploy API (additive response field) and Admin with their own smoke gates; do not enable Storefront flag or publish a new group arrangement yet.
- Verify a candidate Storefront image, API/Shop provenance, and PR602 mount preservation. Review old-vs-new nav parity.
- On explicit owner approval, build the Storefront candidate with `NEXT_PUBLIC_CANON_L1_NAV_ENABLED=true`; validate desktop/mobile/canonical destinations. Do not require GitHub Actions.
- Rollback: redeploy the retained prior Storefront image or build with the flag OFF, **preserving the home-layout mount and previous containers**. Revert published group rows only from a reviewed snapshot if a separate Admin publication occurred; do not blindly delete groups or touch category/product tables.

## Known incomplete items

- No tests/builds/browser E2E were executed by the GitHub-connected authoring environment.
- Real Production `/nav-groups/` persisted L1 assignments have not been inspected in an authorized session.
- Admin bulk replace now includes a state-hash revision, expected-revision 409 conflict protection, and a PostgreSQL transaction advisory lock to serialize writes. Backend and UI tests remain **unrun**; SQLite cannot prove advisory-lock behavior, so the opt-in PostgreSQL test gate and an Admin two-editor browser check are required. Legacy clients that omit the optional precondition remain a compatibility risk until the cutover is complete.
- API/Storefront deployment requires coordinated ordering; the feature flag does not substitute for API compatibility verification.
- PRs #607/#608/#609 have independent release gates; discount visibility additionally depends on real public product images.
