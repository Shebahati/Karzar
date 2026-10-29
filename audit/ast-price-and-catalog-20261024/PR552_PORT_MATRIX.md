# PR #552 → main port matrix

Base: `fbdde92cdb0f0c4087f42a0d58251fd659125469` (origin/main post-#564)
Source PR #552: `55f2971391cb26c649c57b773458221fc281282c`
Merge-base with main lineage: `dff7824b11f9fdb22bbe3cd5baf894a436b9e4e4`
Files in #552 branch vs merge-base: **72**

| Path | Disposition |
|------|-------------|
| `.gitignore` | ported |
| `alembic/versions/d2e3f4a5b6c7_ast_catalog_execution_batches.py` | already-in-main |
| `aods/registry/document-registry.yaml` | ported (three-way merge vs 552) |
| `audit/ast-price-and-catalog-20261024/sanitized/BACKUP_EVIDENCE.sha256` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/COMMERCIAL_PRICING_DECISION.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/CREATE_HOLD_RECOVERY_PLAN.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/CREATE_HOLD_RECOVERY_PLAN.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_ALLOWED_SIGNERS` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.template.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE2.template.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE3.template.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_TRUST_ANCHOR.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_FINANCIAL_DECISION_STAGE1.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE_CREATE.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE_UPDATE.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE_UPDATE_STAGE1.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE_UPDATE_STAGE2.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_MANIFEST_BUNDLE_UPDATE_STAGE3.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/OWNER_PUBLIC_KEY_PINNING_EVIDENCE.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/PRICE_POLICY_EVIDENCE.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/PRODUCTION_APPLY_PLAN.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/PRODUCTION_BACKUP_ATTESTATION.template.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/RECONCILIATION_SUMMARY.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/STAGE1_OWNER_DIGITAL_SIGNATURE_INSTRUCTIONS.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/STAGE1_PRODUCTION_PREFLIGHT_SNAPSHOT.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/STAGE1_SIGNING_AND_PREFLIGHT_HANDOFF.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_CANARY_MANIFESTS.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_COHORT_OWNER_PACKAGE.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_COHORT_PREFLIGHT.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_MANUFACTURER_QA_HOLD_COHORT.csv` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_MANUFACTURER_QA_HOLD_COHORT.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_MANUFACTURER_QA_HOLD_RECOVERY.md` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_OWNER_EVIDENCE_INDEX.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_QA_COVERAGE_REPORT.json` | ported |
| `audit/ast-price-and-catalog-20261024/sanitized/UPDATE_SOURCE_VERIFICATION_REGISTRY.json` | ported |
| `frontend/Storefront/e2e/hero-calibrated-campaign.spec.ts` | intentionally-excluded |
| `frontend/Storefront/src/components/home/campaign-hero-slide.tsx` | intentionally-excluded |
| `scripts/catalog_target/ast_price_catalog_apply.py` | ported |
| `scripts/catalog_target/ast_price_catalog_backup_attestation.py` | ported |
| `scripts/catalog_target/ast_price_catalog_category_map.py` | ported |
| `scripts/catalog_target/ast_price_catalog_constants.py` | ported |
| `scripts/catalog_target/ast_price_catalog_database_identity.py` | ported |
| `scripts/catalog_target/ast_price_catalog_execution.py` | ported |
| `scripts/catalog_target/ast_price_catalog_execution_store.py` | ported |
| `scripts/catalog_target/ast_price_catalog_git_identity.py` | ported |
| `scripts/catalog_target/ast_price_catalog_hold_recovery.py` | ported |
| `scripts/catalog_target/ast_price_catalog_manifest_acceptance.py` | ported |
| `scripts/catalog_target/ast_price_catalog_one_time.py` | ported |
| `scripts/catalog_target/ast_price_catalog_owner_acceptance_signature.py` | ported |
| `scripts/catalog_target/ast_price_catalog_owner_acceptance_trust.py` | ported |
| `scripts/catalog_target/ast_price_catalog_rebuild_verified_update.py` | ported |
| `scripts/catalog_target/ast_price_catalog_reconcile.py` | ported |
| `scripts/catalog_target/ast_price_catalog_source_verification.py` | ported |
| `scripts/catalog_target/ast_price_catalog_stage1_bindings.py` | ported |
| `scripts/catalog_target/ast_price_catalog_update_canary.py` | ported |
| `scripts/catalog_target/ast_price_catalog_update_owner_package.py` | ported |
| `scripts/catalog_target/ast_price_catalog_update_preflight.py` | ported |
| `scripts/ops/ast_price_catalog_apply_once.py` | ported |
| `tests/ast_apply_test_support.py` | ported |
| `tests/conftest.py` | ported (three-way merge vs 552) |
| `tests/test_ast_price_catalog_apply.py` | ported |
| `tests/test_ast_price_catalog_apply_integration.py` | ported |
| `tests/test_ast_price_catalog_apply_postgres.py` | ported |
| `tests/test_ast_price_catalog_apply_postgres_canary.py` | ported |
| `tests/test_ast_price_catalog_hold_recovery.py` | ported |
| `tests/test_ast_price_catalog_manifest_gates.py` | ported |
| `tests/test_ast_price_catalog_owner_acceptance_signature.py` | ported |
| `tests/test_ast_price_catalog_reconcile.py` | ported |
| `tests/test_ast_price_catalog_update_canary.py` | ported |
| `tests/test_brand_logo_url_migration_integration.py` | ported (three-way merge vs 552) |
| `tests/test_knowledge_unit_dimensions_prompt150.py` | ported (three-way merge vs 552) |

## Counts

- already-in-main: 1
- intentionally-excluded: 2
- ported: 69
