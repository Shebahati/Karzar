"""Regression tests for Alembic current stdout parsing and migration gate."""

from __future__ import annotations

import os
import sys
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
        verify_database_cluster_identity(
            env={
                "POSTGRES_DB": "karzar_staging",
                "KARZAR_EXPECTED_POSTGRES_DB": "karzar_staging",
            },
        )


def test_verify_database_cluster_identity_requires_expected_postgres_db():
    with pytest.raises(RevisionInspectError, match="missing_KARZAR_EXPECTED_POSTGRES_DB"):
        verify_database_cluster_identity(
            env={
                "POSTGRES_USER": "u",
                "POSTGRES_PASSWORD": "p",
                "POSTGRES_DB": "karzar_staging",
                "KARZAR_EXPECTED_PRODUCTION_SID": "7703896985343488034",
            },
        )


def test_verify_database_cluster_identity_requires_postgres_db():
    with pytest.raises(RevisionInspectError, match="missing_POSTGRES_DB"):
        verify_database_cluster_identity(
            env={
                "POSTGRES_USER": "u",
                "POSTGRES_PASSWORD": "p",
                "KARZAR_EXPECTED_POSTGRES_DB": "karzar_staging",
                "KARZAR_EXPECTED_PRODUCTION_SID": "7703896985343488034",
            },
        )


def test_verify_database_cluster_identity_rejects_postgres_db_mismatch():
    with pytest.raises(RevisionInspectError, match="postgres_db_identity_mismatch"):
        verify_database_cluster_identity(
            env={
                "POSTGRES_USER": "u",
                "POSTGRES_PASSWORD": "p",
                "POSTGRES_DB": "karzar_staging",
                "KARZAR_EXPECTED_POSTGRES_DB": "other_db",
                "KARZAR_EXPECTED_PRODUCTION_SID": "7703896985343488034",
            },
        )


@pytest.fixture
def fake_asyncpg(monkeypatch):
    """Install fake asyncpg; optional connect_error, sid, dbname, connect_kwargs capture."""

    state: dict = {"connect_kwargs": []}

    def install(
        *,
        sid: str = "7703896985343488034",
        dbname: str = "karzar_staging",
        connect_error: Exception | None = None,
    ) -> dict:
        conn = MagicMock()

        async def _fetchval(query: str):
            if "system_identifier" in query:
                return sid
            return dbname

        conn.fetchval = _fetchval

        async def _close():
            return None

        conn.close = _close

        async def _connect(**kwargs):
            state["connect_kwargs"].append(kwargs)
            if connect_error is not None:
                raise connect_error
            return conn

        fake = MagicMock()
        fake.connect = _connect
        monkeypatch.setitem(sys.modules, "asyncpg", fake)
        return state

    return install


def test_verify_database_cluster_identity_matches(monkeypatch, fake_asyncpg):
    capture = fake_asyncpg()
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
    assert capture["connect_kwargs"][-1]["database"] == "karzar_staging"
    assert capture["connect_kwargs"][-1]["host"] == "db"


def test_verify_database_cluster_identity_sid_mismatch(fake_asyncpg):
    fake_asyncpg(sid="wrong-sid")
    with pytest.raises(RevisionInspectError, match="cluster_system_identifier_mismatch"):
        verify_database_cluster_identity(
            env=_cluster_env(),
        )


def test_verify_database_cluster_identity_forbidden_production_sid(fake_asyncpg):
    fake_asyncpg(sid="7664189378775347234")
    with pytest.raises(RevisionInspectError, match="connected_to_forbidden_production_cluster"):
        verify_database_cluster_identity(
            env={
                **_cluster_env(),
                "KARZAR_FORBIDDEN_PRODUCTION_SID": "7664189378775347234",
            },
        )


def test_verify_database_cluster_identity_expected_sid_equals_forbidden():
    with pytest.raises(RevisionInspectError, match="expected_sid_matches_forbidden_production_cluster"):
        verify_database_cluster_identity(
            env={
                **_cluster_env(),
                "KARZAR_EXPECTED_PRODUCTION_SID": "7664189378775347234",
                "KARZAR_FORBIDDEN_PRODUCTION_SID": "7664189378775347234",
            },
        )


def test_verify_database_cluster_identity_connection_failure(fake_asyncpg):
    fake_asyncpg(connect_error=OSError("connection refused"))
    with pytest.raises(RevisionInspectError, match="database_connection_failed"):
        verify_database_cluster_identity(env=_cluster_env())


def _cluster_env() -> dict[str, str]:
    return {
        "POSTGRES_USER": "u",
        "POSTGRES_PASSWORD": "p",
        "POSTGRES_SERVER": "db",
        "POSTGRES_PORT": "5432",
        "POSTGRES_DB": "karzar_staging",
        "KARZAR_EXPECTED_POSTGRES_DB": "karzar_staging",
        "KARZAR_EXPECTED_PRODUCTION_SID": "7703896985343488034",
    }


@pytest.fixture
def upgrade_spy(monkeypatch):
    calls: list[dict] = []

    def _run(*, env=None):
        calls.append({"env": dict(env or {})})

    monkeypatch.setattr(inspect_mod, "run_alembic_upgrade_head", _run)
    return calls


def _authorized_gate_env(stub_bin: Path, current_file: Path, **overrides: str) -> dict[str, str]:
    env = _gate_env(
        stub_bin,
        current_file,
        KARZAR_MIGRATION_MODE="authorized-upgrade",
        RUN_MIGRATIONS="1",
        **overrides,
    )
    env.setdefault("POSTGRES_USER", "u")
    env.setdefault("POSTGRES_PASSWORD", "p")
    env.setdefault("POSTGRES_SERVER", "db")
    env.setdefault("POSTGRES_PORT", "5432")
    if not env.get("POSTGRES_DB", "").strip():
        env["POSTGRES_DB"] = "karzar_staging"
    env.setdefault("KARZAR_EXPECTED_POSTGRES_DB", env["POSTGRES_DB"])
    env.setdefault("KARZAR_EXPECTED_PRODUCTION_SID", "7703896985343488034")
    return env


def _bind_fake_cluster(
    fake_asyncpg,
    env: dict[str, str],
    *,
    sid: str | None = None,
    dbname: str | None = None,
    connect_error: Exception | None = None,
):
    return fake_asyncpg(
        sid=sid if sid is not None else env["KARZAR_EXPECTED_PRODUCTION_SID"],
        dbname=dbname if dbname is not None else env["POSTGRES_DB"],
        connect_error=connect_error,
    )


def test_authorized_upgrade_succeeds_and_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    _bind_fake_cluster(fake_asyncpg, env)
    run_migration_gate(
        mode="authorized-upgrade",
        expected_head=EXPECTED_HEAD,
        run_migrations="1",
        env=env,
    )
    assert len(upgrade_spy) == 1
    assert upgrade_spy[0]["env"]["POSTGRES_DB"] == env["POSTGRES_DB"]


def test_authorized_upgrade_postgres_db_mismatch_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    env["POSTGRES_DB"] = "karzar_staging"
    env["KARZAR_EXPECTED_POSTGRES_DB"] = "other_db"
    with pytest.raises(RevisionInspectError, match="postgres_db_identity_mismatch"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_missing_expected_postgres_db_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    env.pop("KARZAR_EXPECTED_POSTGRES_DB", None)
    with pytest.raises(RevisionInspectError, match="missing_KARZAR_EXPECTED_POSTGRES_DB"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_missing_postgres_db_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    env.pop("POSTGRES_DB", None)
    with pytest.raises(RevisionInspectError, match="missing_POSTGRES_DB"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_expected_sid_equals_forbidden_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    env["KARZAR_EXPECTED_PRODUCTION_SID"] = "7664189378775347234"
    env["KARZAR_FORBIDDEN_PRODUCTION_SID"] = "7664189378775347234"
    with pytest.raises(RevisionInspectError, match="expected_sid_matches_forbidden_production_cluster"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_sid_mismatch_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    _bind_fake_cluster(fake_asyncpg, env, sid="not-the-expected-cluster")
    with pytest.raises(RevisionInspectError, match="cluster_system_identifier_mismatch"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_connection_failure_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(stub_alembic_bin, current)
    _bind_fake_cluster(fake_asyncpg, env, connect_error=OSError("connection refused"))
    with pytest.raises(RevisionInspectError, match="database_connection_failed"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []


def test_authorized_upgrade_forbidden_sid_never_runs_migration(
    stub_alembic_bin,
    tmp_path,
    fake_asyncpg,
    upgrade_spy,
):
    current = tmp_path / "current.txt"
    current.write_text(f"{EXPECTED_HEAD} (head)\n", encoding="utf-8")
    env = _authorized_gate_env(
        stub_alembic_bin,
        current,
        KARZAR_FORBIDDEN_PRODUCTION_SID="7664189378775347234",
    )
    _bind_fake_cluster(fake_asyncpg, env, sid="7664189378775347234")
    with pytest.raises(RevisionInspectError, match="connected_to_forbidden_production_cluster"):
        run_migration_gate(
            mode="authorized-upgrade",
            expected_head=EXPECTED_HEAD,
            run_migrations="1",
            env=env,
        )
    assert upgrade_spy == []
