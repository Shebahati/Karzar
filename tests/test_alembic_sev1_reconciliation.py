"""SEV1 Alembic reconciliation — graph, packaging, entrypoint (never live)."""

from __future__ import annotations

import asyncio
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

import pytest
from app.services.alembic_revision_compat import get_alembic_script_directory

from tests.conftest import USE_POSTGRES_TESTS
from tests.migration_disposable_db import connect_disposable, disposable_migration_database

requires_postgres = pytest.mark.skipif(not USE_POSTGRES_TESTS, reason="requires PostgreSQL")

REPO_ROOT = Path(__file__).resolve().parents[1]
D2E3_BLOB_SHA256 = "6b3ec8350c6e5868d55293905a4325e32c21b42d"
MERGE_HEAD = "g9h0i1j2k3l4"
BACKEND_SEED = REPO_ROOT / "app" / "data" / "seeds" / "hero_design_r0.json"
BACKEND_SEED_SHA = REPO_ROOT / "app" / "data" / "seeds" / "hero_design_r0.sha256"
EXPECTED_R0_SHA = "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674"
STOREFRONT_PACK = REPO_ROOT / "frontend" / "Storefront" / "public" / "hero-design.json"
DOCKERFILE_STAGING = REPO_ROOT / "deploy" / "staging" / "Dockerfile.staging"
ENTRYPOINT = REPO_ROOT / "docker-entrypoint.sh"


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
    blob = subprocess.check_output(
        ["git", "hash-object", str(path)],
        cwd=REPO_ROOT,
        text=True,
    ).strip()
    assert blob == D2E3_BLOB_SHA256


def test_additive_merge_graph_preserves_f2a3_and_d2e3_bodies():
    script = get_alembic_script_directory()
    assert script.get_heads() == [MERGE_HEAD]
    hero = script.get_revision("f2a3b4c5d6e7")
    assert set(hero.down_revision) == {"a2b3c4d5e6f7", "a3f410b5c6d7"}
    ast = script.get_revision("d2e3f4a5b6c7")
    assert ast.down_revision == "a3f410b5c6d7"
    merge = script.get_revision(MERGE_HEAD)
    assert set(merge.down_revision) == {"f2a3b4c5d6e7", "d2e3f4a5b6c7"}


def test_backend_hero_seed_bundle_sha256():
    assert BACKEND_SEED.is_file()
    sha = hashlib.sha256(BACKEND_SEED.read_bytes()).hexdigest()
    assert sha == EXPECTED_R0_SHA
    assert BACKEND_SEED_SHA.read_text(encoding="utf-8").strip() == EXPECTED_R0_SHA
    if STOREFRONT_PACK.is_file():
        assert hashlib.sha256(STOREFRONT_PACK.read_bytes()).hexdigest() == EXPECTED_R0_SHA


def test_staging_dockerfile_injects_hero_pack_for_f2a3_path():
    text = DOCKERFILE_STAGING.read_text(encoding="utf-8")
    assert "app/data/seeds/hero_design_r0.json" in text
    assert "/app/frontend/Storefront/public/hero-design.json" in text


def test_backend_deploy_tree_excludes_frontend_but_includes_seed():
    """Mirrors karzar_backend_rsync_excludes used for live /opt/karzar/Karzar sync."""
    script = REPO_ROOT / "deploy" / "staging" / "scripts" / "deploy-tree-lib.sh"
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "tree"
        tree.mkdir()
        subprocess.run(
            [
                "bash",
                "-c",
                (
                    f'source "{script}" && mkdir -p "{tree}" && '
                    "mapfile -d '' _ex < <(karzar_backend_rsync_excludes) && "
                    f'rsync -a "${{_ex[@]}}" "{REPO_ROOT}/" "{tree}/"'
                ),
            ],
            check=True,
            cwd=REPO_ROOT,
        )
        assert not (tree / "frontend").exists()
        seed = tree / "app" / "data" / "seeds" / "hero_design_r0.json"
        assert seed.is_file()
        digest = hashlib.sha256(seed.read_bytes()).hexdigest()
        assert digest == EXPECTED_R0_SHA


def test_entrypoint_run_migrations_gate_documented_in_script():
    text = ENTRYPOINT.read_text(encoding="utf-8")
    assert 'RUN_MIGRATIONS:-0' in text or "RUN_MIGRATIONS" in text
    assert "Skipping alembic" in text
    assert "Applying database migrations" in text


def test_f2a3_seed_guard_skips_data_only_not_table_ddl():
    hero_mig = REPO_ROOT / "alembic" / "versions" / "f2a3b4c5d6e7_hero_design_revisions.py"
    text = hero_mig.read_text(encoding="utf-8")
    assert "hero_design_published WHERE id = 1" in text
    assert "op.create_table" in text
    assert "if exists:" in text


@requires_postgres
def test_live_revision_equivalent_upgrade_path_to_merge_head():
    """Simulate live at d2e3 then upgrade head (applies f2a3 + merge)."""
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
                elif expected_rev == MERGE_HEAD:
                    assert ast is not None
                    assert hero is not None
            finally:
                await conn.close()

        _run_alembic(db_name, "upgrade", "a3f410b5c6d7")
        _run_alembic(db_name, "upgrade", "d2e3f4a5b6c7")
        asyncio.run(assert_state("d2e3f4a5b6c7"))
        _run_alembic(db_name, "upgrade", "head")
        asyncio.run(assert_state(MERGE_HEAD))


@requires_postgres
def test_f2a3_only_environment_applies_d2e3_then_merge():
    """Env that reached old main head f2a3 before AST merge exists."""
    with disposable_migration_database() as db_name:
        _run_alembic(db_name, "upgrade", "f2a3b4c5d6e7")
        _run_alembic(db_name, "upgrade", "head")

        async def read_rev() -> str:
            conn = await connect_disposable(db_name)
            try:
                return await conn.fetchval("SELECT version_num FROM alembic_version")
            finally:
                await conn.close()

        assert asyncio.run(read_rev()) == MERGE_HEAD
