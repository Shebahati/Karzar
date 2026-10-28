"""SEV1 Alembic reconciliation — graph + disposable Postgres rehearsal (never live)."""

from __future__ import annotations

import asyncio
import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from app.services.alembic_revision_compat import get_alembic_script_directory

from tests.conftest import USE_POSTGRES_TESTS
from tests.migration_disposable_db import connect_disposable, disposable_migration_database

requires_postgres = pytest.mark.skipif(not USE_POSTGRES_TESTS, reason="requires PostgreSQL")

REPO_ROOT = Path(__file__).resolve().parents[1]
D2E3_BLOB_SHA256 = "6b3ec8350c6e5868d55293905a4325e32c21b42d"
HERO_PACK = REPO_ROOT / "frontend" / "Storefront" / "public" / "hero-design.json"
EXPECTED_R0_SHA = "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674"


def _alembic_env(db_name: str) -> dict[str, str]:
    env = os.environ.copy()
    env["POSTGRES_DB"] = db_name
    env.setdefault("APP_ENV", "development")
    env.setdefault("KARZAR_DATA_PLANE", "development")
    env.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    return env


def _run_alembic(db_name: str, *args: str) -> None:
    subprocess.run(
        ["alembic", *args],
        cwd=REPO_ROOT,
        env=_alembic_env(db_name),
        check=True,
        capture_output=True,
        text=True,
    )


def test_d2e3_migration_file_matches_pr552_blob():
    path = REPO_ROOT / "alembic" / "versions" / "d2e3f4a5b6c7_ast_catalog_execution_batches.py"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    blob = subprocess.check_output(
        ["git", "hash-object", str(path)],
        cwd=REPO_ROOT,
        text=True,
    ).strip()
    assert blob == D2E3_BLOB_SHA256
    assert path.read_text(encoding="utf-8").count("ast_catalog_execution_batches") >= 2


def test_alembic_single_head_and_production_reconciliation_graph():
    script = get_alembic_script_directory()
    assert script.get_heads() == ["f2a3b4c5d6e7"]
    hero = script.get_revision("f2a3b4c5d6e7")
    assert set(hero.down_revision) == {"a2b3c4d5e6f7", "d2e3f4a5b6c7"}
    d2e3 = script.get_revision("d2e3f4a5b6c7")
    assert d2e3.down_revision == "a3f410b5c6d7"


def test_hero_design_pack_present_for_f2a3_seed():
    assert HERO_PACK.is_file(), "Docker COPY must include Storefront public hero-design.json"
    sha = hashlib.sha256(HERO_PACK.read_bytes()).hexdigest()
    assert sha == EXPECTED_R0_SHA


@requires_postgres
def test_ast_revision_equivalent_upgrade_to_head():
    """Rehearse live plane: a3f410 → d2e3 (AST) → head (Hero merge)."""
    with disposable_migration_database() as db_name:

        async def assert_state(expected_rev: str) -> None:
            conn = await connect_disposable(db_name)
            try:
                rev = await conn.fetchval("SELECT version_num FROM alembic_version")
                assert rev == expected_rev
                ast = await conn.fetchval(
                    "SELECT to_regclass('public.ast_catalog_execution_batches')",
                )
                hero = await conn.fetchval(
                    "SELECT to_regclass('public.hero_design_revisions')",
                )
                if expected_rev == "d2e3f4a5b6c7":
                    assert ast is not None
                    assert hero is None
                elif expected_rev == "f2a3b4c5d6e7":
                    assert ast is not None
                    assert hero is not None
                    published = await conn.fetchval(
                        "SELECT COUNT(*) FROM hero_design_published WHERE id = 1",
                    )
                    assert published == 1
            finally:
                await conn.close()

        _run_alembic(db_name, "upgrade", "a3f410b5c6d7")
        asyncio.run(assert_state("a3f410b5c6d7"))
        _run_alembic(db_name, "upgrade", "d2e3f4a5b6c7")
        asyncio.run(assert_state("d2e3f4a5b6c7"))
        _run_alembic(db_name, "upgrade", "head")
        asyncio.run(assert_state("f2a3b4c5d6e7"))
        # Idempotent head re-run (duplicate-object safeguards in f2a3 seed path)
        _run_alembic(db_name, "upgrade", "head")
        asyncio.run(assert_state("f2a3b4c5d6e7"))


@requires_postgres
def test_d2e3_upgrade_is_idempotent_at_revision():
    with disposable_migration_database() as db_name:
        _run_alembic(db_name, "upgrade", "a3f410b5c6d7")
        _run_alembic(db_name, "upgrade", "d2e3f4a5b6c7")
        _run_alembic(db_name, "upgrade", "d2e3f4a5b6c7")

        async def read_rev() -> str:
            conn = await connect_disposable(db_name)
            try:
                return await conn.fetchval("SELECT version_num FROM alembic_version")
            finally:
                await conn.close()

        assert asyncio.run(read_rev()) == "d2e3f4a5b6c7"
