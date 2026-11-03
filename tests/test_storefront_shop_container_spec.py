"""Unit tests for storefront_shop_container_spec.py (rollback argv fidelity)."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_PY = ROOT / "deploy/staging/scripts/storefront_shop_container_spec.py"
RUN_SPEC = ROOT / "deploy/staging/scripts/test-fixtures/run-spec.json"


def test_print_run_preserves_production_port_and_image_id():
    proc = subprocess.run(
        ["python3", str(SPEC_PY), "print-run", str(RUN_SPEC)],
        check=True,
        capture_output=True,
        text=True,
    )
    line = proc.stdout.strip()
    assert "127.0.0.1:3000:3000" in line
    assert "unless-stopped" in line
    assert "sha256:previmage" in line
    assert "3010" not in line


def test_run_spec_fixture_has_image_id_not_tag_only():
    spec = json.loads(RUN_SPEC.read_text(encoding="utf-8"))
    assert spec["image_id"].startswith("sha256:")
    assert spec["image_ref"].startswith("karzar-shop:")
