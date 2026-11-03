"""Regression tests for Alembic current stdout parsing and migration gate."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from scripts.ops import karzar_alembic_revision_inspect as inspect_mod
from scripts.ops.karzar_alembic_revision_inspect import (
    RevisionInspectError,
    parse_alembic_current_output,
    run_migration_gate,
    verify_database_cluster_identity,
    verify_expected_head,
)

EXPECTED_HEAD = "j0k1l2m3n4o5"
D2E3 = "d2e3f4a5b6c7"
G9H0 = "g9h0i1j2k3l4"

REALISTIC_ALEMBIC_CURRENT_BANNER = """\
Alembic target identity:
APP ENV:      development
DB ENV:       development (inferred=yes (default))
DB NAME:      karzar_staging
DB SERVER:    karzar_reh_pg
MEDIA ENV:    development
WRITE POLICY: local_category_a_default
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
j0k1l2m3n4o5 (head) (mergepoint)
"""


def test_parse_identity_banner_plus_single_head():
    assert parse_alembic_current_output(REALISTIC_ALEMBIC_CURRENT_BANNER) == (EXPECTED_HEAD,)


def test_parse_genuine_multiple_revision_lines():
    stdout = f"{D2E3} (head)\n{G9H0} (head)\n"
    assert parse_alembic_current_output(stdout) == (D2E3, G9H0)


def test_parse_empty_output():
    assert parse_alembic_current_output("") == ()


def test_parse_malformed_revision_line_ignored():
    stdout = "Rev: not-a-valid-revision\nshort\n"
    assert parse_alembic_current_output(stdout) == ()


def test_verify_unexpected_head():
    inspection = inspect_mod.RevisionInspection(
        revisions=(D2E3,),
        raw_output="",
        alembic_exit_code=0,
        alembic_stderr="",
    )
    with pytest.raises(RevisionInspectError, match="schema_mismatch"):
        verify_expected_head(inspection, expected=EXPECTED_HEAD)


def test_parse_correct_head_with_head_suffix():
    assert parse_alembic_current_output(f"{EXPECTED_HEAD} (head)\n") == (EXPECTED_HEAD,)


@pytest.fixture
def stub_alembic_bin(tmp_path: Path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "alembic"
    script.write_text(
        "#!/usr/bin/env bash\n"
        "case \"$1\" in\n"
        "  current) cat \"${KARZAR_STUB_ALEMBIC_CURRENT_FILE:?}\"; exit \"${KARZAR_STUB_ALEMBIC_CURRENT_EXIT:-0}\" ;;\n"
        "  upgrade) exit \"${KARZAR_STUB_ALEMBIC_UPGRADE_FAIL:-0}\" ;;\n"
        "  *) exit 2 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return bin_dir


def _gate_env(stub_bin: Path, current_file: Path, **overrides: str) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{stub_bin}:{env.get('PATH', '')}"
    env["KARZAR_STUB_ALEMBIC_CURRENT_FILE"] = str(current_file)
    env["KARZAR_STUB_ALEMBIC_CURRENT_EXIT"] = overrides.pop("current_exit", "0")
    env["KARZAR_STUB_ALEMBIC_UPGRADE_FAIL"] = overrides.pop("upgrade_fail", "0")
    env.setdefault("KARZAR_MIGRATION_MODE", "normal")
    env.setdefault("KARZAR_EXPECTED_ALEMBIC_HEAD", EXPECTED_HEAD)
    env.setdefault("RUN_MIGRATIONS", "0")
    env.update(overrides)
    return env


def test_normal_mode_succeeds_on_correct_schema(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(REALISTIC_ALEMBIC_CURRENT_BANNER, encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current, KARZAR_MIGRATION_MODE="normal")
    run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_normal_mode_fails_on_schema_mismatch(stub_alembic_bin, tmp_path):
    current = tmp_path / "current.txt"
    current.write_text(f"{D2E3} (head)\n", encoding="utf-8")
    env = _gate_env(stub_alembic_bin, current, KARZAR_MIGRATION_MODE="normal")
    with pytest.raises(RevisionInspectError, match="schema_mismatch"):
        run_migration_gate(mode="normal", expected_head=EXPECTED_HEAD, run_migrations="0", env=env)


def test_verify_database_cluster_identity_requires_expected_sid():
    with pytest.raises(RevisionInspectError, match="missing_KARZAR_EXPECTED_PRODUCTION_SID"):
        verify_database_cluster_identity(env={"POSTGRES_DB": "karzar_staging"})


def test_verify_database_cluster_identity_matches(monkeypatch):
    conn = MagicMock()

    async def _fetchval(query: str):
        if "system_identifier" in query:
            return "7703896985343488034"
        return "karzar_staging"

    conn.fetchval = _fetchval

    async def _close():
        return None

    conn.close = _close

    async def _connect(**kwargs):
        return conn

    fake_asyncpg = MagicMock()
    fake_asyncpg.connect = _connect
    monkeypatch.setitem(__import__("sys").modules, "asyncpg", fake_asyncpg)

    verify_database_cluster_identity(
        env={
            "POSTGRES_USER": "u",
            "POSTGRES_PASSWORD": "p",
            "POSTGRES_SERVER": "db",
            "POSTGRES_PORT": "5432",
            "POSTGRES_DB": "karzar_staging",
            "KARZAR_EXPECTED_PRODUCTION_SID": "7703896985343488034",
            "KARZAR_EXPECTED_POSTGRES_DB": "karzar_staging",
        },
    )
