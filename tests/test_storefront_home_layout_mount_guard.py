"""No-network regression tests for safe karzar_shop bind mount recreation."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "deploy/staging/scripts/storefront_shop_container_spec.py"

_spec = importlib.util.spec_from_file_location("shop_mount_spec", SCRIPT)
assert _spec and _spec.loader
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

SOURCE = "/opt/karzar/state/home-layout"
TARGET = "/app/runtime/home-layout"


def inspect_row(*, readonly: bool = True, host_bind: str | None = None):
    return {
        "Name": "/karzar_shop",
        "Image": "sha256:priorimage",
        "Config": {
            "Image": "karzar-shop:sha-old",
            "Env": ["NODE_ENV=production", f"HOME_LAYOUT_SHARED_DIR={TARGET}"],
            "Labels": {"org.opencontainers.image.revision": "a" * 40},
        },
        "HostConfig": {
            "PortBindings": {
                "3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "3000"}]
            },
            "RestartPolicy": {"Name": "unless-stopped"},
            "Binds": [host_bind] if host_bind is not None else None,
            "NetworkMode": "bridge",
        },
        "Mounts": [
            {
                "Type": "bind",
                "Source": SOURCE,
                "Destination": TARGET,
                "RW": not readonly,
            }
        ],
    }


def _captured_spec(row):
    return {
        "container_name": "karzar_shop",
        "image_id": row["Image"],
        "image_ref": row["Config"]["Image"],
        "host_config": {
            "binds": mod._effective_binds(row),
            "port_bindings": row["HostConfig"]["PortBindings"],
            "restart_policy": row["HostConfig"]["RestartPolicy"],
            "network_mode": row["HostConfig"]["NetworkMode"],
        },
        "config": {"env": row["Config"]["Env"], "labels": row["Config"]["Labels"]},
    }


def test_effective_mount_recovery_when_hostconfig_binds_is_null():
    row = inspect_row()
    assert row["HostConfig"]["Binds"] is None
    spec = _captured_spec(row)
    mod.require_home_layout(spec)
    argv = mod.build_run_argv(spec, "karzar-shop:sha-new", include_oci_image_labels=False)
    assert argv.count("-v") == 1
    assert f"{SOURCE}:{TARGET}:ro" in argv
    assert f"HOME_LAYOUT_SHARED_DIR={TARGET}" in argv
    assert argv[-1] == "karzar-shop:sha-new"


def test_capture_uses_effective_mounts_and_rollback_preserves_them(tmp_path, monkeypatch):
    row = inspect_row()
    monkeypatch.setattr(
        mod.subprocess,
        "run",
        lambda *args, **kw: subprocess.CompletedProcess(args[0], 0, json.dumps([row]), ""),
    )
    out = tmp_path / "state" / "run-spec.json"
    mod.capture("karzar_shop", out)
    spec = json.loads(out.read_text())
    mod.require_home_layout(spec)
    assert spec["host_config"]["binds"] == [f"{SOURCE}:{TARGET}:ro"]
    assert out.stat().st_mode & 0o777 == 0o600
    assert f"{SOURCE}:{TARGET}:ro" in mod.build_run_argv(spec)


def test_matching_original_hostconfig_bind_is_preserved_once():
    spec = _captured_spec(inspect_row(host_bind=f"{SOURCE}:{TARGET}:ro"))
    mod.require_home_layout(spec)
    assert len(spec["host_config"]["binds"]) == 1


@pytest.mark.parametrize(
    "row",
    [
        inspect_row(readonly=False),
        inspect_row(host_bind=f"{SOURCE}:{TARGET}:rw"),
        inspect_row(host_bind="/some/other/path:" + TARGET + ":ro"),
    ],
)
def test_readwrite_or_disagreement_is_rejected(row):
    with pytest.raises(RuntimeError):
        spec = _captured_spec(row)
        mod.require_home_layout(spec)


def test_layout_env_missing_or_wrong_is_rejected():
    spec = _captured_spec(inspect_row())
    spec["config"]["Env"] = ["NODE_ENV=production"]
    with pytest.raises(RuntimeError):
        mod.require_home_layout(spec)
    spec["config"]["Env"] = ["HOME_LAYOUT_SHARED_DIR=/tmp/other"]
    with pytest.raises(RuntimeError):
        mod.require_home_layout(spec)


def test_unlisted_or_unsupported_effective_mount_type_rejected():
    row = inspect_row()
    row["Mounts"].append(
        {"Type": "volume", "Name": "hidden", "Destination": "/something", "RW": True}
    )
    with pytest.raises(RuntimeError):
        mod._effective_binds(row)


def test_verify_live_layout_requires_exact_effective_bind(monkeypatch):
    spec = _captured_spec(inspect_row())
    row = inspect_row()
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, json.dumps([row]), "")
    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    mod.verify_live_layout(spec, "karzar_shop")
    row["Mounts"][0]["RW"] = True
    with pytest.raises(RuntimeError):
        mod.verify_live_layout(spec, "karzar_shop")


def test_deploy_script_checks_layout_before_swap_and_after_restore():
    deploy = (ROOT / "deploy/staging/scripts/deploy-storefront-only.sh").read_text()
    helper = (ROOT / "deploy/staging/scripts/storefront-only-deploy-lib.sh").read_text()
    assert "require-home-layout" in deploy
    assert "verify-live-layout" in deploy
    assert 'rollback_shop "home_layout_mount_mismatch"' in deploy
    assert "--mount" in helper
    assert "readonly" in helper
    assert "HOME_LAYOUT_SHARED_SOURCE=PASS" in helper
