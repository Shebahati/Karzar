# Taxonomy Phase 1B — 27 protected industrial oils: LIVE READ-ONLY pilot

Status: \`PENDING_LIVE_READONLY_EXECUTION\` (issue #583). This is not a completed recount or product-level approval.

## Frozen source and scope

- Frozen B2 census: \`audit/taxonomy-phase1b-route-b2-architecture-review-2026-10-18/E-SENSITIVE-CATEGORY-DOSSIER.csv\` (category 156; exactly 27 protected non-deleted product IDs).
- Proposed semantic target identity: \`KZ.CAT.FLUIDS_INDUSTRIAL_OIL\` under \`KZ.CAT.BUYER_FLUIDS\`.
- Approved buyer-facing L1 display name: «روغن و سیالات صنعتی», recorded in draft PR #582.
- Frozen historical census date: 2026-10-15. Do **not** use its counts as current production facts.
- Issue: https://github.com/Shebahati/Karzar/issues/583

## Execution (operator's Ubuntu with SSH host configured)

Use a **clean separate worktree** or switch safely to this PR's branch. Do not discard local uncommitted changes. From repository root:

\`\`\`bash
python3 -m unittest discover -s tests -p 'test_taxonomy_oils_156_readonly.py' -v

OUT="$HOME/Downloads/KARZAR_TAXONOMY_OILS_156_REVIEW_20261103"
python3 scripts/audit_taxonomy_oils_156_readonly.py \
  --ssh-host karzar-vps \
  --out-dir "$OUT"

(cd "$OUT" && sha256sum -c SHA256SUMS.txt)
\`\`\`

The output directory must be **new or empty**, and cannot be inside the repository. No production access from CI.

## What the script proves

Before *any* catalog query, it verifies the VPS hostname \`srv5944957438\`, PostgreSQL container \`lathe_postgres\`, database and user \`karzar_staging\`, PostgreSQL system identifier \`7664189378775347234\`, and \`transaction_read_only=on\` using the existing guarded \`audit_taxonomy_phase1b_baseline.collect_identity\`. All catalog reads are wrapped by the pre-existing Phase 1B \`BEGIN; SET TRANSACTION READ ONLY; ...; ROLLBACK\` method.

Products and categories are fetched in separate read-only transactions; the results are **not** a fully atomic cross-table snapshot. The product export omits \`deleted_at IS NOT NULL\`; thus a protected ID absent from that export is **NOT_IN_NONDELETED_CENSUS**, not proof of deletion.

Files, kept **only in the operator's local output directory**:
- \`00-IDENTITY-AND-RECOUNT.json\` — attested live identity, timestamps, 135-category/6,536-product baseline comparisons, selected cohort counts (116/117/118/156/164/55), protected movement/missing/new counts
- \`01-27-PROTECTED-OILS-REVIEW.csv\` — exactly 27 frozen IDs, present/missing status, current SKU, brand, technical ProductType, category, active/available/base price and held destination code
- \`02-NEW-IN-156-REVIEW.csv\` — any currently non-deleted products newly in 156, outside the frozen 27
- \`SHA256SUMS.txt\` — local file integrity

**No assumptions:** no live output is claimed before the operator runs the command; no search-volume estimates; no technical identity proven by an inherited category; no automatic category assignments or deletions.

## Acceptance and stop rules

1. Stop if VPS, database, PostgreSQL system ID, transaction read-only status, frozen dossier or unique product ID checks fail.
2. Report the number of historical 27 currently present, moved, absent from non-deleted catalog, and new in legacy category 156.
3. Human-review each of the 27 by manufacturer data sheet / exact product identity. Confirm whether each is a metalworking oil, cutting fluid, lubricant, or out-of-scope item; track uncertainty explicitly.
4. Cross-check changes in total categories and non-deleted products, and the selected 116/117/118/156/164/55 category cohort counts. These are diagnostics, **not** migration authorization.
5. Only after a separate Owner approval could a future mapping/deployment PR be considered. The current gate remains \`CATEGORY_APPLY=NO\`, \`PRODUCT_REASSIGNMENT=NO\`, \`SEO_DEPLOYMENT=NO\`, \`PRODUCTION_MUTATION=NO\`.

No merge, Production write, import, rehome, category publish, URL redirect or SEO deploy is authorized by this audit.
