"""No-DB regression tests for opt-in length-class proposal; v1 remains unchanged."""

from app.domain.product_naming import NAMING_STANDARD_VERSION, build_product_name_v1
from app.domain.product_naming_v11_length_class import (
    LengthClassPreviewInput,
    preview_caliper_length_class_title,
)


def sample(**overrides):
    row = dict(
        product_id=1833,
        product_type_code="INTERNAL_GROOVE_CALIPER",
        canonical_product_type_fa="کولیس دیجیتال شیار داخلی",
        brand_display_fa="اینسایز",
        manufacturer_code="1178-300",
        range_min_mm=25,
        range_max_mm=300,
        length_class_cm=30,
        length_class_evidence_id="OEM/owner-reviewed/1178-300",
        product_type_governed=True,
        manufacturer_code_governed=True,
        brand_display_governed=True,
        range_fact_published_and_governed=True,
        length_class_source_governed=True,
    )
    row.update(overrides)
    return LengthClassPreviewInput(**row)


def test_exact_approved_pilot_preview_no_apply():
    preview = preview_caliper_length_class_title(sample())
    assert preview.state == "REVIEW_REQUIRED"
    assert preview.proposed_name == (
        "کولیس دیجیتال شیار داخلی ۳۰ سانتی‌متری اینسایز "
        "کد 1178-300، ۲۵–۳۰۰ میلی‌متر"
    )
    assert "OWNER_APPROVAL_REQUIRED" in preview.reason_codes


def test_does_not_derive_length_class_from_300mm():
    preview = preview_caliper_length_class_title(
        sample(length_class_cm=None, length_class_evidence_id=None)
    )
    assert preview.state == "HOLD"
    assert preview.proposed_name is None
    assert "LENGTH_CLASS_EVIDENCE_MISSING" in preview.reason_codes


def test_source_governance_is_not_equivalent_to_code_or_range():
    preview = preview_caliper_length_class_title(sample(length_class_source_governed=False))
    assert preview.state == "HOLD"


def test_conflicting_length_class_holds():
    preview = preview_caliper_length_class_title(sample(length_class_cm=20))
    assert preview.state == "HOLD"
    assert "LENGTH_CLASS_RANGE_CONFLICT" in preview.reason_codes


def test_missing_published_governed_range_holds():
    preview = preview_caliper_length_class_title(sample(range_fact_published_and_governed=False))
    assert preview.state == "HOLD"


def test_unreviewed_product_type_and_oem_hold():
    preview = preview_caliper_length_class_title(sample(product_type_code="GEN_CALIPER", manufacturer_code_governed=False))
    assert preview.state == "HOLD"
    assert "PRODUCT_TYPE_NOT_IN_PILOT" in preview.reason_codes


def test_code_native_order_never_reversed():
    preview = preview_caliper_length_class_title(sample(manufacturer_code="75-1111"))
    assert preview.proposed_name is not None
    assert "کد 75-1111،" in preview.proposed_name
    assert "1111-75" not in preview.proposed_name


def test_invalid_range_holds():
    for minimum, maximum in ((300, 25), (-1, 300), (0, 0), (0, True)):
        preview = preview_caliper_length_class_title(
            sample(range_min_mm=minimum, range_max_mm=maximum)
        )
        assert preview.state == "HOLD"


def test_cannot_duplicate_length_class_in_type():
    preview = preview_caliper_length_class_title(
        sample(canonical_product_type_fa="کولیس دیجیتال ۳۰ سانتی‌متری")
    )
    assert preview.state == "HOLD"


def test_legacy_v1_stays_independently_versioned_and_unchanged():
    assert NAMING_STANDARD_VERSION == "karzar_product_naming_v1"
    assert "length_class" not in build_product_name_v1.__code__.co_varnames
