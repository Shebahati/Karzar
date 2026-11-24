"""Category spec-template registry and resolver for product entry forms."""

import json
from pathlib import Path
from typing import Any

from app.db.models.product import Category

FeatureDetailTemplate = dict[str, Any]
FeatureTemplate = dict[str, Any]
SpecTemplate = dict[str, Any]

# ---------------------------------------------------------------------------
# Template definitions (returned to the admin panel as JSON)
# ---------------------------------------------------------------------------

_DEFAULT_TEMPLATE: SpecTemplate = {
    "technical_specs": {
        "suggested_keys": ["material", "standard", "grade", "coating"],
        "value_options": {
            "material": ["کارباید", "HSS", "HSS-Co", "سرامیک"],
            "standard": ["DIN", "ISO", "ANSI"],
            "grade": [],
            "coating": ["TiN", "TiAlN", "AlTiN", "CVD", "PVD"],
        },
    },
    "features": [
        {"key": "is_original", "label": "اورجینال", "type": "boolean"},
        {"key": "has_certification", "label": "دارای گواهی", "type": "boolean"},
    ],
    "dimensions": {"suggested_keys": ["L", "W", "H"]},
}

_MEASUREMENT_PRECISE_TEMPLATE: SpecTemplate = {
    "technical_specs": {
        "suggested_keys": [
            "range",
            "accuracy",
            "resolution",
            "material",
            "standard",
            "battery_type",
        ],
        "value_options": {
            "range": ["0-150mm", "0-200mm", "0-300mm", "0-600mm"],
            "accuracy": ["±0.02mm", "±0.03mm", "±0.01mm"],
            "resolution": ["0.01mm", "0.001mm", "0.0005\""],
            "material": ["فولاد ضدزنگ", "Stainless steel", "کربن"],
            "standard": ["DIN862", "ISO13385", "JIS"],
            "battery_type": ["CR2032", "SR44", "LR44"],
        },
    },
    "features": [
        {"key": "waterproof", "label": "ضدآب (IP)", "type": "boolean"},
        {"key": "data_output", "label": "خروجی داده", "type": "boolean"},
        {"key": "auto_power_off", "label": "خاموش شدن خودکار", "type": "boolean"},
        {
            "key": "has_buttons",
            "label": "دارای دکمه",
            "type": "boolean",
            "detail": {
                "key": "buttons_list",
                "label": "چه دکمه‌هایی دارد؟",
                "type": "string_array",
                "placeholder": "on/off",
            },
        },
        {
            "key": "has_certification",
            "label": "گواهی بازرسی",
            "type": "boolean",
            "detail": {
                "key": "certification_text",
                "label": "متن گواهی",
                "type": "string",
                "placeholder": "Supplied with manufacturer inspection certificate",
            },
        },
    ],
    "dimensions": {"suggested_keys": ["L", "a", "b", "c", "d"]},
}

_INSERT_TEMPLATE: SpecTemplate = {
    "technical_specs": {
        "suggested_keys": ["grade", "coating", "geometry", "insert_shape", "corner_radius_mm"],
        "value_options": {
            "grade": ["GC4325", "IC907", "TP2500", "YBC251"],
            "coating": ["CVD", "PVD", "TiAlN", "AlTiN"],
            "geometry": ["PM", "MM", "MF"],
            "insert_shape": ["C (80°)", "D (55°)", "V (35°)", "W (80°)"],
            "corner_radius_mm": ["0.4", "0.8", "1.2"],
        },
    },
    "features": [
        {"key": "coolant_through", "label": "آبسردکن داخلی", "type": "boolean"},
        {"key": "is_original", "label": "اورجینال", "type": "boolean"},
    ],
    "dimensions": {"suggested_keys": ["IC", "S", "r", "d"]},
}

_END_MILL_TEMPLATE: SpecTemplate = {
    "technical_specs": {
        "suggested_keys": ["diameter_mm", "flutes", "coating", "helix_angle", "length_of_cut_mm"],
        "value_options": {
            "diameter_mm": ["6", "8", "10", "12", "16", "20"],
            "flutes": ["2", "3", "4", "6"],
            "coating": ["AlTiN", "TiN", "DLC", "بدون روکش"],
            "helix_angle": ["30°", "35°", "45°", "50°"],
            "length_of_cut_mm": [],
        },
    },
    "features": [
        {"key": "coolant_through", "label": "آبسردکن داخلی", "type": "boolean"},
        {"key": "is_original", "label": "اورجینال", "type": "boolean"},
    ],
    "dimensions": {"suggested_keys": ["D", "L", "Lc", "d_shank"]},
}

_DRILL_TEMPLATE: SpecTemplate = {
    "technical_specs": {
        "suggested_keys": ["diameter_mm", "material", "standard", "point_angle", "flute_length_mm"],
        "value_options": {
            "diameter_mm": ["3", "5", "8", "10", "13", "16"],
            "material": ["HSS", "HSS-Co5", "کارباید", "کبالت"],
            "standard": ["DIN338", "DIN1897", "DIN340"],
            "point_angle": ["118°", "135°", "140°"],
            "flute_length_mm": [],
        },
    },
    "features": [
        {"key": "coolant_through", "label": "آبسردکن داخلی", "type": "boolean"},
        {"key": "is_original", "label": "اورجینال", "type": "boolean"},
    ],
    "dimensions": {"suggested_keys": ["D", "L", "Lc"]},
}

_TEMPLATES_BY_KEY: dict[str, SpecTemplate] = {
    "default": _DEFAULT_TEMPLATE,
    "measurement": _MEASUREMENT_PRECISE_TEMPLATE,
    "insert": _INSERT_TEMPLATE,
    "insert_holder": _INSERT_TEMPLATE,
    "end_mill": _END_MILL_TEMPLATE,
    "drill": _DRILL_TEMPLATE,
}


def resolve_spec_template(
    category: Category,
    categories_by_id: dict[int, Category],
) -> SpecTemplate:
    """Pick the best template using category.spec_template_key and ancestor keys."""
    current: Category | None = category
    while current is not None:
        key = current.spec_template_key
        if key and key in _TEMPLATES_BY_KEY:
            return _deep_copy_template(_TEMPLATES_BY_KEY[key])
        current = (
            categories_by_id.get(current.parent_id)
            if current.parent_id is not None
            else None
        )

    return _deep_copy_template(_DEFAULT_TEMPLATE)


def _deep_copy_template(template: SpecTemplate) -> SpecTemplate:
    """Return a shallow-safe copy so callers cannot mutate module constants."""
    import copy

    return copy.deepcopy(template)


# Persian labels for technical_specs keys (templates store English keys only).
_TECH_SPEC_KEY_LABELS_FA: dict[str, str] = {
    "material": "جنس",
    "standard": "استاندارد",
    "grade": "گرید",
    "coating": "پوشش",
    "range": "بازه اندازه‌گیری",
    "accuracy": "دقت",
    "resolution": "رزولوشن",
    "battery_type": "نوع باتری",
    "geometry": "ژئومتری",
    "insert_shape": "شکل اینسرت",
    "corner_radius_mm": "شعاع گوشه (mm)",
    "diameter_mm": "قطر (mm)",
    "flutes": "تعداد تیغه",
    "helix_angle": "زاویه مارپیچ",
    "length_of_cut_mm": "طول برش (mm)",
    "point_angle": "زاویه نوک",
    "flute_length_mm": "طول شیار (mm)",
}


def collect_storefront_spec_labels() -> dict[str, str]:
    """Build a compact key → Persian label map from all registered templates."""
    labels: dict[str, str] = dict(_TECH_SPEC_KEY_LABELS_FA)
    for template in _TEMPLATES_BY_KEY.values():
        for feature in template.get("features", []):
            if not isinstance(feature, dict):
                continue
            key = feature.get("key")
            label = feature.get("label")
            if key and label:
                labels[str(key)] = str(label)
            detail = feature.get("detail")
            if isinstance(detail, dict):
                detail_key = detail.get("key")
                detail_label = detail.get("label")
                if detail_key and detail_label:
                    labels[str(detail_key)] = str(detail_label)
    registry_path = Path(__file__).resolve().parents[1] / "utils" / "pdp_spec_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    labels.update(registry["flat_labels"])
    return labels


def extract_spec_filter_options(template: SpecTemplate) -> dict[str, list[str]]:
    """Return technical spec filter value options for storefront filter UI."""
    technical = template.get("technical_specs", {})
    if not isinstance(technical, dict):
        return {}
    value_options = technical.get("value_options", {})
    if not isinstance(value_options, dict):
        return {}
    return {
        str(key): list(values) if isinstance(values, list) else []
        for key, values in value_options.items()
    }
