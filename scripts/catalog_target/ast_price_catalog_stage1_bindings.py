"""Immutable Stage 1 financial/manifest bindings (owner-approved, do not change)."""

from __future__ import annotations

from typing import Any

from catalog_target.ast_price_catalog_constants import PRICING_POLICY_ID
from catalog_target.sales_wave_apply import ApplyAbort

STAGE1_APPROVED_PRODUCT_IDS: tuple[int, ...] = (1067, 1078, 1168, 1176, 1680)
STAGE1_EXPECTED_UPDATE_COUNT = 5
STAGE1_STAGE_MANIFEST_SHA256 = (
    "ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2"
)
STAGE1_MASTER_UPDATE_MANIFEST_SHA256 = (
    "7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379"
)
STAGE1_OWNER_BUNDLE_SHA256 = (
    "49f953370267ae4bd647dba47420b7d1738710d9ce7cf645658aa313dce2ab92"
)
STAGE1_PRODUCT_ID_ALLOWLIST_SHA256 = (
    "35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da"
)
STAGE1_FINANCIAL_REVIEW_COMMIT_SHA = "65fdc144d42a9f66e9c286c4d0a23d441b4be04f"


def assert_stage1_acceptance_record_material_bindings(
    record: dict[str, Any],
    *,
    bundle: dict[str, Any],
    cohort: str,
    update_stage: str,
) -> None:
    if cohort != "update":
        raise ApplyAbort("acceptance_record_apply_cohort_mismatch")
    if update_stage != "stage1":
        raise ApplyAbort("acceptance_record_update_stage_mismatch")
    if str(record.get("apply_cohort") or "") != "update":
        raise ApplyAbort("acceptance_record_apply_cohort_field_mismatch")
    if str(record.get("update_stage") or "").strip().lower() != "stage1":
        raise ApplyAbort("acceptance_record_update_stage_field_mismatch")
    if str(record.get("pricing_policy_id") or "") != PRICING_POLICY_ID:
        raise ApplyAbort("acceptance_record_pricing_policy_mismatch")
    if int(record.get("expected_update_count") or -1) != STAGE1_EXPECTED_UPDATE_COUNT:
        raise ApplyAbort("acceptance_record_expected_update_count_mismatch")
    ids = record.get("product_ids") or []
    if sorted(int(i) for i in ids) != sorted(STAGE1_APPROVED_PRODUCT_IDS):
        raise ApplyAbort("acceptance_record_product_ids_mismatch")
    if str(record.get("stage_manifest_sha256") or "") != STAGE1_STAGE_MANIFEST_SHA256:
        raise ApplyAbort("acceptance_record_stage_manifest_sha256_mismatch")
    master_sha = str(record.get("master_update_manifest_sha256") or "")
    if master_sha != STAGE1_MASTER_UPDATE_MANIFEST_SHA256:
        raise ApplyAbort("acceptance_record_master_manifest_sha256_mismatch")
    if str(record.get("manifest_bundle_sha256") or "") != STAGE1_OWNER_BUNDLE_SHA256:
        raise ApplyAbort("acceptance_record_manifest_bundle_sha256_mismatch")
    allowlist_sha = str(record.get("product_id_allowlist_sha256") or "")
    if allowlist_sha != STAGE1_PRODUCT_ID_ALLOWLIST_SHA256:
        raise ApplyAbort("acceptance_record_allowlist_sha256_mismatch")
    if str(bundle.get("manifest_bundle_sha256") or "") != STAGE1_OWNER_BUNDLE_SHA256:
        raise ApplyAbort("owner_bundle_manifest_bundle_sha256_mismatch_stage1")
    if str(bundle.get("stage_manifest_sha256") or "") != STAGE1_STAGE_MANIFEST_SHA256:
        raise ApplyAbort("owner_bundle_stage_manifest_sha256_mismatch_stage1")
