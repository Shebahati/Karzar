"""Behavioral tests for docker-entrypoint migration gate (stubbed Alembic)."""

from __future__ import annotations

import os
import stat
import subprocess
import textwrap
from pathlib import Path

import pytest
from scripts.ops import karzar_alembic_revision_inspect as inspect_mod
from scripts.ops.karzar_alembic_revision_inspect import (
    RevisionInspectError,
    inspect_alembic_current,
    parse_alembic_current_output,
    run_migration_gate,
    verify_expected_head,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = REPO_ROOT / "docker-entrypoint.sh"
EXPECTED_HEAD = "j0k1l2m3n4o5"
G9H0 = "g9h0i1j2k3l4"
D2E3 = "d2e3f4a5b6c7"
_UNSET = object()


@pytest.fixture(autouse=True)
def _noop_cluster_verify_for_gate_tests(monkeypatch):
    """Authorized-upgrade tests stub Alembic only; skip live Postgres attestation."""
    monkeypatch.setattr(
        inspect_mod,
        "verify_database_cluster_identity",
        lambda *, env: None,
    )


def test_parse_alembic_current_accepts_alphanumeric_g9h0_head():
    stdout = f"{G9H0} (head)\n"
    assert parse_alembic_current_output(stdout) == (G9H0,)


def test_parse_alembic_current_rejects_malformed_only():
    assert parse_alembic_current_output("Rev: not-a-valid-revision\n") == ()


def test_verify_expected_head_rejects_multiple_heads():
    inspection = inspect_mod.RevisionInspection(
        revisions=(D2E3, G9H0),
        raw_output="",
        alembic_exit_code=0,
        alembic_stderr="",
    )
    with pytest.raises(RevisionInspectError, match="multiple_heads"):
        verify_expected_head(inspection, expected=EXPECTED_HEAD)


def test_verify_expected_head_rejects_alembic_failure():
    inspection = inspect_mod.RevisionInspection(
        revisions=(),
        raw_output="",
        alembic_exit_code=1,
        alembic_stderr="connection refused",
    )
    with pytest.raises(RevisionInspectError, match="alembic_current_failed"):
        verify_expected_head(inspection, expected=EXPECTED_HEAD)


@pytest.fixture
def stub_alembic_bin(tmp_path: Path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "alembic"
    script.write_text(
        textwrap.dedent(
            """\
            #!/usr/bin/env bash
            set -euo pipefail
            cmd="${1:-}"
            sub="${2:-}"
            case "$cmd" in
              current)
                cat "${KARZAR_STUB_ALEMBIC_CURRENT_FILE:?}"
                exit "${KARZAR_STUB_ALEMBIC_CURRENT_EXIT:-0}"
                ;;
              upgrade)
                if [[ "$sub" != "head" ]]; then
                  echo "unsupported upgrade target" >&2
                  exit 2
                fi
                if [[ "${KARZAR_STUB_ALEMBIC_UPGRADE_FAIL:-0}" == "1" ]]; then
                  echo "upgrade failed" >&2
                  exit 1
                fi
                echo "upgrade ok"
                exit 0
                ;;
              *)
                echo "unknown alembic command: $*" >&2
                exit 2
                ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return bin_dir


def _gate_env(
    stub_bin: Path,
    *,
    current_file: Path,
    mode: str = "recovery",
    expected: str = "",
    run_migrations: str = "0",
    current_exit: str = "0",
    upgrade_fail: str = "0",
) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{stub_bin}:{env.get('PATH', '')}"
    env["KARZAR_STUB_ALEMBIC_CURRENT_FILE"] = str(current_file)
    env["KARZAR_STUB_ALEMBIC_CURRENT_EXIT"] = current_exit
    env["KARZAR_STUB_ALEMBIC_UPGRADE_FAIL"] = upgrade_fail
    env["KARZAR_MIGRATION_MODE"] = mode
    env["KARZAR_EXPECTED_ALEMBIC_HEAD"] = expected
    env["RUN_MIGRATIONS"] = run_migrations
    return env


def test_migration_gate_unknown_mode_fails_closed():
    with pytest.raises(RevisionInspectError, match="unknown_KARZAR_MIGRATION_MODE"):
        run_migration_gate(mode="upgrade-now", expected_head="", run_migrations="0")


def test_migration_gate_empty_string_mode_is_not_recovery_fallback():
    """Explicit empty mode must not fall through to recovery (entrypoint default is separate)."""
    with pytest.raises(RevisionInspectError, match="unknown_KARZAR_MIGRATION_MODE"):
        run_migration_gate(mode="", expected_head="", run_migrations="0")


def test_migration_gate_recovery_skips_alembic_without_expected_head(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3}\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current, mode="recovery")
    run_migration_gate(mode="recovery", expected_head="", run_migrations="1", env=env)


def test_migration_gate_normal_requires_expected_head(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _gate_env(
        stub_alembic_bin,
        current_file=current,
        mode="normal",
        expected=EXPECTED_HEAD,
    )
    run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_migration_gate_normal_fails_when_expected_head_missing(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current, mode="normal", expected="")
    with pytest.raises(RevisionInspectError, match="missing_KARZAR_EXPECTED_ALEMBIC_HEAD"):
        run_migration_gate(mode="normal", expected_head="", run_migrations="0", env=env)


def test_migration_gate_normal_fails_on_g9h0_mismatch(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current, mode="normal", expected=G9H0)
    with pytest.raises(RevisionInspectError, match="schema_mismatch"):
        run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_migration_gate_authorized_upgrade_requires_expected_and_run_migrations(
    stub_alembic_bin,
    tmp_path,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _gate_env(
        stub_alembic_bin,
        current_file=current,
        mode="authorized-upgrade",
        expected=EXPECTED_HEAD,
        run_migrations="1",
    )
    run_migration_gate(
        mode="authorized-upgrade",
        expected_head=EXPECTED_HEAD,
        run_migrations="1",
        env=env,
    )


def test_migration_gate_authorized_upgrade_fails_when_upgrade_fails(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3}\n", encoding="utf-8")
    env = _gate_env(
        stub_alembic_bin,
        current_file=current,
        mode="authorized-upgrade",
        expected=EXPECTED_HEAD,
        run_migrations="1",
        upgrade_fail="1",
    )
    with pytest.raises(RevisionInspectError, match="alembic_upgrade_failed"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )


def test_inspect_alembic_current_uses_stub_with_final_head(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current)
    inspection = inspect_alembic_current(env=env)
    assert inspection.revisions == (EXPECTED_HEAD,)


def test_docker_entrypoint_runs_gate_before_uvicorn_stub(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    uvicorn_stub = tmp_path / "uvicorn"
    uvicorn_stub.write_text(
        "#!/bin/sh\necho ENTRYPOINT_UVICORN_STUB\nexit 0\n",
        encoding="utf-8",
    )
    uvicorn_stub.chmod(uvicorn_stub.stat().st_mode | stat.S_IXUSR)
    env = _gate_env(
        stub_alembic_bin,
        current_file=current,
        mode="normal",
        expected=EXPECTED_HEAD,
    )
    env["PATH"] = f"{stub_alembic_bin}:{tmp_path}:{env['PATH']}"
    proc = subprocess.run(
        ["sh", str(ENTRYPOINT)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Migration mode normal" in proc.stdout
    assert "ENTRYPOINT_UVICORN_STUB" in proc.stdout


def test_migration_gate_normal_fails_on_multiple_current_heads(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3} (head)\n{G9H0} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current, mode="normal", expected=G9H0)
    with pytest.raises(RevisionInspectError, match="multiple_heads"):
        run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_migration_gate_normal_propagates_alembic_current_failure(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text("", encoding="utf-8")
    env = _gate_env(
        stub_alembic_bin,
        current_file=current,
        mode="normal",
        expected=EXPECTED_HEAD,
        current_exit="1",
    )
    with pytest.raises(RevisionInspectError, match="alembic_current_failed"):
        run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_docker_entrypoint_fails_closed_on_missing_expected_head(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current_file=current, mode="normal", expected="")
    proc = subprocess.run(
        ["sh", str(ENTRYPOINT)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "missing_KARZAR_EXPECTED_ALEMBIC_HEAD" in proc.stderr


def _entrypoint_integration_env(
    stub_alembic_bin: Path,
    tmp_path: Path,
    *,
    migration_mode: str | None | object = _UNSET,
) -> dict[str, str]:
    """Build env for real `sh docker-entrypoint.sh` runs. migration_mode: omit key, str, or \"\"."""
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3}\n", encoding="utf-8")
    uvicorn_stub = tmp_path / "uvicorn"
    uvicorn_stub.write_text(
        "#!/bin/sh\necho ENTRYPOINT_UVICORN_STUB\nexit 0\n",
        encoding="utf-8",
    )
    uvicorn_stub.chmod(uvicorn_stub.stat().st_mode | stat.S_IXUSR)
    env = os.environ.copy()
    env["PATH"] = f"{stub_alembic_bin}:{tmp_path}:{env.get('PATH', '')}"
    env["KARZAR_STUB_ALEMBIC_CURRENT_FILE"] = str(current)
    env["KARZAR_STUB_ALEMBIC_CURRENT_EXIT"] = "0"
    env["KARZAR_STUB_ALEMBIC_UPGRADE_FAIL"] = "0"
    env.pop("KARZAR_EXPECTED_ALEMBIC_HEAD", None)
    env["RUN_MIGRATIONS"] = "0"
    if migration_mode is _UNSET:
        env.pop("KARZAR_MIGRATION_MODE", None)
    else:
        env["KARZAR_MIGRATION_MODE"] = migration_mode  # type: ignore[assignment]
    return env


def test_docker_entrypoint_unset_migration_mode_runs_recovery(stub_alembic_bin, tmp_path):
    env = _entrypoint_integration_env(stub_alembic_bin, tmp_path, migration_mode=_UNSET)
    proc = subprocess.run(
        ["sh", str(ENTRYPOINT)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Migration mode recovery" in proc.stdout
    assert "ENTRYPOINT_UVICORN_STUB" in proc.stdout


def test_docker_entrypoint_empty_migration_mode_fails_before_server(stub_alembic_bin, tmp_path):
    env = _entrypoint_integration_env(stub_alembic_bin, tmp_path, migration_mode="")
    proc = subprocess.run(
        ["sh", str(ENTRYPOINT)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "empty_KARZAR_MIGRATION_MODE" in proc.stderr
    assert "ENTRYPOINT_UVICORN_STUB" not in proc.stdout


def test_docker_entrypoint_invalid_migration_mode_fails_before_server(stub_alembic_bin, tmp_path):
    env = _entrypoint_integration_env(stub_alembic_bin, tmp_path, migration_mode="not-a-valid-mode")
    proc = subprocess.run(
        ["sh", str(ENTRYPOINT)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "unknown_KARZAR_MIGRATION_MODE" in proc.stderr
    assert "ENTRYPOINT_UVICORN_STUB" not in proc.stdout
