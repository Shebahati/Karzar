from app.utils.specifications import normalize_specifications_for_api, specifications_for_storage


def test_admin_roundtrip_preserves_feature_arrays_accessories_and_extensions():
    raw = {
        "technical_specs": {"accuracy": "0.02 mm"},
        "dimensions": {"L_mm": 0.0},
        "features": {"buttons_list": ["zero", "on/off"], "waterproof": False, "count": 0, "custom": {"a": 1}},
        "optional_accessories": ["7315-25", 12],
        "legacy_source": {"catalog": "source"},
        "pdp_verified_feature_keys": ["waterproof"],
    }
    assert specifications_for_storage(normalize_specifications_for_api(raw, audience="admin")) == raw
    public = normalize_specifications_for_api(raw)
    assert public["features"]["buttons_list"] == ["zero", "on/off"]
    assert public["features"]["count"] == 0
    assert "custom" not in public["features"]
    assert public["optional_accessories"] == raw["optional_accessories"]


def test_storage_does_not_discard_custom_feature_values():
    raw = {"features": {"numbers": [1, 2], "unknown": None, "custom": {"a": 1}}}
    assert specifications_for_storage(raw)["features"] == raw["features"]



def test_legacy_feature_array_is_preserved_in_admin_and_storage():
    raw = {
        "technical_specs": {"accuracy": "0.02 mm"},
        "dimensions": {},
        "features": ["legacy description", {"key": "custom", "value": True}],
        "optional_accessories": [],
        "authority": "legacy",
    }
    admin = normalize_specifications_for_api(raw, audience="admin")
    assert admin["features"] == raw["features"]
    admin["technical_specs"]["accuracy"] = "0.03 mm"
    stored = specifications_for_storage(admin)
    assert stored["features"] == raw["features"]
    assert stored["authority"] == "legacy"
    assert stored["technical_specs"]["accuracy"] == "0.03 mm"
    assert normalize_specifications_for_api(raw)["features"] == {}
