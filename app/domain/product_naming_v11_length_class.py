"""Phase 3B5: isolated, opt-in preview for approved Persian caliper length-class wording.

NOT wired to Product.name writers, API, importers, or storefront.
This does not alter the existing karzar_product_naming_v1 engine.
Buyer-facing "30-centimeter class" is not the physical instrument's length.
"""

from __future__ import annotations

from dataclasses import dataclass

PILOT_VERSION = "karzar_product_naming_v1_1_length_class_proposal"
ALLOWED_PRODUCT_TYPES = frozenset({"INTERNAL_GROOVE_CALIPER"})
_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


@dataclass(frozen=True)
class LengthClassPreviewInput:
    product_id: int
    product_type_code: str
    canonical_product_type_fa: str
    brand_display_fa: str
    manufacturer_code: str
    range_min_mm: int
    range_max_mm: int
    length_class_cm: int | None
    length_class_evidence_id: str | None
    product_type_governed: bool = False
    manufacturer_code_governed: bool = False
    brand_display_governed: bool = False
    range_fact_published_and_governed: bool = False
    length_class_source_governed: bool = False


@dataclass(frozen=True)
class LengthClassPreview:
    product_id: int
    proposed_name: str | None
    state: str  # REVIEW_REQUIRED or HOLD; NEVER automatic RENAME_SAFE
    reason_codes: tuple[str, ...]
    naming_standard_version: str = PILOT_VERSION


def _valid_positive_integer(value: object) -> bool:
    return type(value) is int and value > 0


def _fa(value: int) -> str:
    return str(value).translate(_PERSIAN_DIGITS)


def preview_caliper_length_class_title(row: LengthClassPreviewInput) -> LengthClassPreview:
    """Render a review-only proposal from *separately governed* inputs.

    In particular, never guess the centimeter class from the OEM suffix or
    from range_max_mm. Both class and its evidence must be explicitly supplied.
    A class/max-range consistency test is necessary but never sufficient proof.
    """
    problems: list[str] = []
    if row.product_type_code not in ALLOWED_PRODUCT_TYPES:
        problems.append("PRODUCT_TYPE_NOT_IN_PILOT")
    if not row.product_type_governed or not row.canonical_product_type_fa.strip():
        problems.append("PRODUCT_TYPE_NOT_GOVERNED")
    if not row.manufacturer_code_governed or not row.manufacturer_code.strip():
        problems.append("OEM_IDENTITY_NOT_GOVERNED")
    if not row.brand_display_governed or not row.brand_display_fa.strip():
        problems.append("BRAND_DISPLAY_NOT_GOVERNED")
    if not row.range_fact_published_and_governed:
        problems.append("MEASUREMENT_RANGE_NOT_GOVERNED")
    if not (
        _valid_positive_integer(row.range_max_mm)
        and type(row.range_min_mm) is int
        and 0 <= row.range_min_mm < row.range_max_mm
    ):
        problems.append("INVALID_MEASUREMENT_RANGE")
    if not (
        row.length_class_source_governed
        and row.length_class_evidence_id is not None
        and bool(row.length_class_evidence_id.strip())
        and _valid_positive_integer(row.length_class_cm)
    ):
        problems.append("LENGTH_CLASS_EVIDENCE_MISSING")
    elif (
        row.length_class_cm is not None
        and _valid_positive_integer(row.range_max_mm)
        and row.length_class_cm * 10 != row.range_max_mm
    ):
        problems.append("LENGTH_CLASS_RANGE_CONFLICT")
    if "سانتی‌متری" in row.canonical_product_type_fa or " کد " in row.canonical_product_type_fa:
        problems.append("CANONICAL_TYPE_ALREADY_CONTAINS_VARIANT_OR_CODE")
    if problems:
        return LengthClassPreview(row.product_id, None, "HOLD", tuple(problems))

    # Exact native OEM sequence stays untouched (e.g. 1178-300, never 300-1178).
    name = (
        f"{row.canonical_product_type_fa.strip()} {_fa(row.length_class_cm)} سانتی‌متری "
        f"{row.brand_display_fa.strip()} کد {row.manufacturer_code.strip()}، "
        f"{_fa(row.range_min_mm)}–{_fa(row.range_max_mm)} میلی‌متر"
    )
    return LengthClassPreview(row.product_id, name, "REVIEW_REQUIRED", ("OWNER_APPROVAL_REQUIRED",))
