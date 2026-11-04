# AST manifest cohort discrepancy report (sanitized evidence)

**Purpose:** Explain reconciled counts **1706**, **1083**, and CREATE **`MANIFEST_ABSENT`** without regenerating manifests or digests.

**Evidence anchors (unchanged):**

- `RECONCILIATION_SUMMARY.json` — ledger balance at source-archive SHA256 `976fca74…`
- `UPDATE_COHORT_PREFLIGHT.json` — UPDATE manifest SHA256 `ba2eb378…`
- `UPDATE_SOURCE_VERIFICATION_REGISTRY.json` — per-row verification registry
- `UPDATE_QA_COVERAGE_REPORT.json` — QA coverage vs master UPDATE list

## 1706 — UPDATE cohort size

- **Meaning:** Rows in `UPDATE_PRODUCTS.csv` (manifest SHA256 `ba2eb3784f7b2026fc7c72a0cbc9260fa4484ec60de6af87cc8cc58720dcb891`) that change `base_price` for existing SKUs under policy `AST_COOPERATION_LIST_RIAL_DIV_10`.
- **Ledger:** `RECONCILIATION_SUMMARY.json` → `primary_outcomes.UPDATE: 1706`; `UPDATE_COHORT_PREFLIGHT.json` → `update_row_count: 1706`.
- **Canary sequencing:** Stage 3 in preflight applies the **full 1706** cohort only after owner authorization (Stages 1–2 are 5 + 50 rows).
- **Not a drift:** This is the authoritative UPDATE manifest row count, not CREATE or HOLD.

## 1083 — verified UPDATE source rows (subset)

- **Meaning:** `UPDATE_SOURCE_VERIFICATION_REGISTRY.json` → `verified_row_count: 1083`.
- **Relationship to 1706:** The verification registry is a **QA / source-alignment artifact** covering rows where supplier PDF/source verification was completed and pinned in the registry JSON. It does **not** replace the UPDATE manifest row count.
- **Gap (1706 − 1083 = 623):** Documented separately as manufacturer-identity QA hold recovery (`UPDATE_MANUFACTURER_QA_HOLD_COHORT.json`, 623-row recoverable cohort in owner evidence). Remaining UPDATE rows are carried on manifest + financial workbook evidence (`UPDATE_OWNER_EVIDENCE_INDEX.json` references `work/UPDATE_FINANCIAL_REVIEW_1706.csv`, off-repo).
- **Port action:** Preserve sanitized JSON as-is; do not recompute verification counts in this port.

## CREATE `MANIFEST_ABSENT`

- **Meaning:** No committed `CREATE_PRODUCTS.csv` manifest in the sanitized bundle; `RECONCILIATION_SUMMARY.json` sets `manifest_sha256_CREATE_PRODUCTS.csv: "MANIFEST_ABSENT"`.
- **Ledger:** Inclusive equation uses CREATE=0 for authoritative keys (`UPDATE+CREATE+UNCHANGED+HOLD+REJECTED=3079`). CREATE work remains in HOLD / recovery plans (`CREATE_HOLD_RECOVERY_PLAN.json`) until owner produces a signed CREATE manifest.
- **Owner bundles:** `OWNER_MANIFEST_BUNDLE*.json` repeat `create_manifest_sha256: "MANIFEST_ABSENT"` by design — not an error in port.
- **Port action:** Do not auto-generate CREATE manifest or SHA256; APPLY gates must continue to reject CREATE APPLY without manifest.

## Commercial gates preserved

- Pricing policy ID: `AST_COOPERATION_LIST_RIAL_DIV_10` (Rial list ÷ 10 → customer `base_price`).
- Supplier cash discount: procurement-only (`proposed_customer_price` uses list_toman from Rial; discount does not reduce storefront price) — see `ast_price_catalog_reconcile.py` and `COMMERCIAL_PRICING_DECISION.md`.

## Owner review

No manifest regeneration performed during lossless port. Discrepancies above are **documented accounting**, not port defects.
