"""Root-capable Docker integration tests for upload volume repair (isolated volumes only)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from scripts.ops import upload_volume_permissions_lib as lib

REPO_ROOT = Path(__file__).resolve().parents[1]
PRODUCT_ID = 9001
LEGACY_UID = 1000
LEGACY_GID = 1000
TARGET_UID = lib.RUNTIME_UID
TARGET_GID = lib.RUNTIME_GID


def _docker_available() -> bool:
    return shutil.which("docker") is not None


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=check,
        text=True,
        capture_output=True,
        cwd=REPO_ROOT,
    )


def _seed_legacy_volume(volume: str) -> None:
    script = (
        "set -euo pipefail; "
        "root=/data/uploads; "
        f"prod=$root/products/{PRODUCT_ID}; "
        "mkdir -p \"$prod\"; "
        f"chown {LEGACY_UID}:{LEGACY_GID} \"$root\" \"$root/products\" \"$prod\"; "
        "chmod 0775 \"$root\" \"$root/products\" \"$prod\"; "
        f"echo legacy-bytes > \"$prod/hero.webp\"; "
        f"chown {LEGACY_UID}:{LEGACY_GID} \"$prod/hero.webp\"; "
        "chmod 0664 \"$prod/hero.webp\""
    )
    proc = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{volume}:/data/uploads",
            "alpine:3.20",
            "sh",
            "-c",
            script,
        ]
    )
    assert proc.returncode == 0, proc.stderr


def _repair_in_docker(
    volume: str,
    *,
    caps: list[str],
    product_ids: list[int] | None = None,
    extra_argv: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    ids = product_ids or [PRODUCT_ID]
    argv = [
        "python3",
        "scripts/ops/repair_upload_product_dir_permissions.py",
        "--root",
        "/data/uploads",
    ]
    for pid in ids:
        argv.extend(["--product-id", str(pid)])
    argv.extend(
        [
            "--apply",
            "--confirm",
            lib.REPAIR_CONFIRM_TOKEN,
            "--runtime-uid",
            str(TARGET_UID),
            "--runtime-gid",
            str(TARGET_GID),
        ]
    )
    if extra_argv:
        argv.extend(extra_argv)
    cmd = [
        "docker",
        "run",
        "--rm",
        "--user",
        "0:0",
        "--cap-drop",
        "ALL",
        "-v",
        f"{volume}:/data/uploads:rw",
        "-v",
        f"{REPO_ROOT}:/karzar:ro",
        "-w",
        "/karzar",
        "-e",
        "PYTHONPATH=/karzar",
    ]
    for cap in caps:
        cmd.extend(["--cap-add", cap])
    cmd.extend(["python:3.12-slim", *argv])
    return _run(cmd, check=False)


def _stat_in_docker(volume: str) -> dict[str, object]:
    script = (
        "import json, os, stat; "
        f"p='/data/uploads/products/{PRODUCT_ID}'; "
        "f=p+'/hero.webp'; "
        "ds=os.stat(p); fs=os.stat(f); "
        "print(json.dumps({'dir_uid':ds.st_uid,'dir_gid':ds.st_gid,'dir_mode':oct(ds.st_mode&0o777),"
        "'file_uid':fs.st_uid,'file_gid':fs.st_gid,'file_mode':oct(fs.st_mode&0o777),'bytes':open(f,'rb').read().decode()}))"
    )
    proc = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{volume}:/data/uploads:ro",
            "python:3.12-slim",
            "python",
            "-c",
            script,
        ]
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip())


@pytest.fixture
def disposable_volume() -> str:
    name = f"karzar_upload_repair_it_{uuid.uuid4().hex[:12]}"
    _run(["docker", "volume", "create", name])
    try:
        _seed_legacy_volume(name)
        yield name
    finally:
        _run(["docker", "volume", "rm", "-f", name], check=False)


@pytest.mark.skipif(not _docker_available(), reason="docker CLI not available")
class TestUploadRepairDockerIntegration:
    def test_cap_chown_alone_insufficient_without_fowner(self, disposable_volume: str):
        proc = _repair_in_docker(disposable_volume, caps=["CAP_CHOWN"])
        assert proc.returncode != 0, proc.stdout
        assert "fchmod" in (proc.stderr + proc.stdout).lower() or "apply_failed" in proc.stderr

    def test_cap_chown_and_fowner_repairs_legacy_metadata(self, disposable_volume: str):
        proc = _repair_in_docker(
            disposable_volume, caps=["CAP_CHOWN", "CAP_FOWNER"]
        )
        assert proc.returncode == 0, proc.stderr + proc.stdout
        meta = _stat_in_docker(disposable_volume)
        assert meta["dir_uid"] == TARGET_UID
        assert meta["dir_gid"] == TARGET_GID
        assert meta["dir_mode"] == oct(lib.TARGET_DIR_MODE)
        assert meta["file_uid"] == TARGET_UID
        assert meta["file_gid"] == TARGET_GID
        assert meta["file_mode"] == oct(lib.TARGET_FILE_MODE)
        assert meta["bytes"] == "legacy-bytes\n"

    def test_idempotent_second_apply(self, disposable_volume: str):
        caps = ["CAP_CHOWN", "CAP_FOWNER"]
        assert _repair_in_docker(disposable_volume, caps=caps).returncode == 0
        second = _repair_in_docker(disposable_volume, caps=caps)
        assert second.returncode == 0, second.stderr
        assert "already_correct=true" in second.stdout

    def test_fail_fast_stops_before_second_product(self, disposable_volume: str):
        proc = _repair_in_docker(
            disposable_volume,
            caps=["CAP_CHOWN", "CAP_FOWNER"],
            product_ids=[99999, PRODUCT_ID],
        )
        assert proc.returncode == 1
        assert "fail_fast=true" in proc.stderr
        assert f"post_verify_ok product_id={PRODUCT_ID}" not in proc.stdout
        meta = _stat_in_docker(disposable_volume)
        assert meta["dir_uid"] == LEGACY_UID

    def test_safe_retry_after_simulated_partial_failure(self, disposable_volume: str):
        """After owner-only partial apply, full re-apply with both caps completes modes."""
        caps_full = ["CAP_CHOWN", "CAP_FOWNER"]
        partial = _repair_in_docker(disposable_volume, caps=["CAP_CHOWN"])
        assert partial.returncode != 0
        retry = _repair_in_docker(disposable_volume, caps=caps_full)
        assert retry.returncode == 0, retry.stderr
        meta = _stat_in_docker(disposable_volume)
        assert meta["file_mode"] == oct(lib.TARGET_FILE_MODE)
