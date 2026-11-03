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


def test_validate_deploy_accepts_production_fixture():
    proc = subprocess.run(
        ["python3", str(SPEC_PY), "validate-deploy", str(RUN_SPEC)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0


def test_deploy_new_argv_preserves_ports_and_env_with_new_image():
    proc = subprocess.run(
        ["python3", str(SPEC_PY), "print-run-with-image", str(RUN_SPEC), "karzar-shop:sha-new"],
        check=True,
        capture_output=True,
        text=True,
    )
    line = proc.stdout.strip()
    assert "127.0.0.1:3000:3000" in line
    assert "NODE_ENV=production" in line
    assert line.endswith("karzar-shop:sha-new")
    assert "org.opencontainers.image.revision" not in line


def test_restore_argv_preserves_previous_oci_revision_label():
    proc = subprocess.run(
        ["python3", str(SPEC_PY), "print-run", str(RUN_SPEC)],
        check=True,
        capture_output=True,
        text=True,
    )
    line = proc.stdout.strip()
    assert (
        "org.opencontainers.image.revision=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        in line
    )
    assert "sha256:previmage" in line


def test_deploy_new_argv_differs_from_restore_on_oci_labels():
    deploy = subprocess.run(
        ["python3", str(SPEC_PY), "print-run-with-image", str(RUN_SPEC), "karzar-shop:sha-new"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    restore = subprocess.run(
        ["python3", str(SPEC_PY), "print-run", str(RUN_SPEC)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert "org.opencontainers.image.revision" in restore
    assert "org.opencontainers.image.revision" not in deploy


def test_write_secure_sets_restrictive_permissions(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("storefront_spec", SPEC_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    target = tmp_path / "state" / "run-spec.json"
    mod._write_secure(target, "{}")
    assert oct(target.stat().st_mode & 0o777) == "0o600"
    assert oct(target.parent.stat().st_mode & 0o777) == "0o700"
    assert (target.stat().st_mode & 0o004) == 0
