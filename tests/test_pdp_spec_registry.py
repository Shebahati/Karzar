import json
from pathlib import Path

from app.services.spec_template_service import collect_storefront_spec_labels

ROOT = Path(__file__).resolve().parents[1]


def test_registry_mirrors_and_audit_coverage():
    backend = (ROOT / "app/utils/pdp_spec_registry.json").read_bytes()
    for path in (
        "frontend/Storefront/src/lib/pdp-spec-registry.json",
        "frontend/admin-panel/src/lib/pdp-spec-registry.json",
    ):
        assert (ROOT / path).read_bytes() == backend
    registry = json.loads(backend)
    entries = registry["entries"]
    observed = [entry for entry in entries if entry["observed"]]
    assert len(observed) == registry["observed_pairs"] == 171
    assert len({(entry["section"], entry["key"]) for entry in entries}) == len(entries)
    assert all(entry["label"] and entry["policy"] for entry in entries)
    labels = collect_storefront_spec_labels()
    assert all(entry["key"] in labels for entry in entries)
    assert labels["battery"] == labels["battery_type"] == "نوع باتری"
