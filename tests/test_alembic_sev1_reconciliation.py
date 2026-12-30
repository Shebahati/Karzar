"""SEV1 Alembic reconciliation — graph, packaging, entrypoint (never live)."""

from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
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
MERGE_HEAD = "j0k1l2m3n4o5"
IMAGE_ROLE_HEAD = "f03dec26img1"
RBAC_HEAD = "rbac02role01"
CURRENT_HEAD = "torob04rec01"
SEV1_MERGE = "g9h0i1j2k3l4"
ADMIN_V2_MERGE = "h8i9j0k1l2m3"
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
    assert script.get_heads() == [CURRENT_HEAD]
    assert script.get_revision(CURRENT_HEAD).down_revision == "torob03cap01"
    assert script.get_revision("torob03cap01").down_revision == "torob02outbox01"
    assert script.get_revision("torob02outbox01").down_revision == RBAC_HEAD
    assert script.get_revision(RBAC_HEAD).down_revision == IMAGE_ROLE_HEAD
    assert script.get_revision(IMAGE_ROLE_HEAD).down_revision == MERGE_HEAD
    hero = script.get_revision("f2a3b4c5d6e7")
    assert set(hero.down_revision) == {"a2b3c4d5e6f7", "a3f410b5c6d7"}
    ast = script.get_revision("d2e3f4a5b6c7")
    assert ast.down_revision == "a3f410b5c6d7"
    sev1 = script.get_revision(SEV1_MERGE)
    assert set(sev1.down_revision) == {"f2a3b4c5d6e7", "d2e3f4a5b6c7"}
    admin = script.get_revision(ADMIN_V2_MERGE)
    assert set(admin.down_revision) == {"f2a3b4c5d6e7", "f6e5d4c3b2a1"}
    final = script.get_revision(MERGE_HEAD)
    assert set(final.down_revision) == {SEV1_MERGE, ADMIN_V2_MERGE}


def test_g9h0_merge_revision_never_required_on_live_plane():
    """Live preflight attests d2e3 only; g9h0 exists for disposable/CI graph honesty."""
    script = get_alembic_script_directory()
    g9 = script.get_revision(SEV1_MERGE)
    assert g9 is not None
    assert set(g9.down_revision) == {"f2a3b4c5d6e7", "d2e3f4a5b6c7"}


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


def test_entrypoint_delegates_migration_policy_to_revision_inspect():
    text = ENTRYPOINT.read_text(encoding="utf-8")
    assert "karzar_alembic_revision_inspect.py" in text
    assert "migration-gate" in text
    assert "KARZAR_MIGRATION_MODE" in text
    assert "KARZAR_EXPECTED_ALEMBIC_HEAD" in text


def test_entrypoint_unset_only_defaults_migration_mode_to_recovery():
    text = ENTRYPOINT.read_text(encoding="utf-8")
    assert "empty_KARZAR_MIGRATION_MODE" in text
    assert '${KARZAR_MIGRATION_MODE+x}' in text or '[ -z "${KARZAR_MIGRATION_MODE+x}" ]' in text
    assert "KARZAR_MIGRATION_MODE:-recovery" not in text


def test_pr552_overlap_only_one_d2e3_revision_file_in_repo():
    paths = list((REPO_ROOT / "alembic" / "versions").glob("d2e3f4a5b6c7*.py"))
    assert paths == [REPO_ROOT / "alembic" / "versions" / "d2e3f4a5b6c7_ast_catalog_execution_batches.py"]


def test_staging_docker_proof_uses_offline_entrypoint_and_no_network():
    text = (REPO_ROOT / "scripts/ops/staging_backend_docker_proof.sh").read_text(encoding="utf-8")
    assert "--entrypoint python3" in text
    assert "--network none" in text
    assert "/var/run/docker.sock" in text


def test_rehearsal_isolation_requires_attested_data_directory():
    env = os.environ.copy()
    env.pop("REHEARSAL_ATTESTED_DATA_DIRECTORY", None)
    env["REHEARSAL_DEDICATED_PG"] = "1"
    env["REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER"] = "9999999999999999999"
    env["REHEARSAL_ATTESTED_INSTANCE_ID"] = "test-instance"
    env["TARGET_PGHOST"] = "127.0.0.1"
    env["TARGET_PGPORT"] = "1"
    env["TARGET_PGUSER"] = "postgres"
    env["TARGET_PGPASSWORD"] = "x"
    proc = subprocess.run(
        ["python3", str(REPO_ROOT / "scripts/ops/alembic_sev1_isolation.py")],
        env=env,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "missing_REHEARSAL_ATTESTED_DATA_DIRECTORY" in proc.stderr


def test_rehearsal_isolation_rejects_live_attested_identifier():
    env = os.environ.copy()
    env["REHEARSAL_DEDICATED_PG"] = "1"
    env["REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER"] = "7664189378775347234"
    env["TARGET_PGHOST"] = "127.0.0.1"
    env["TARGET_PGPORT"] = "1"
    env["TARGET_PGUSER"] = "postgres"
    env["TARGET_PGPASSWORD"] = "x"
    proc = subprocess.run(
        ["python3", str(REPO_ROOT / "scripts/ops/alembic_sev1_isolation.py")],
        env=env,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "REHEARSAL_ISOLATION_FAILED" in proc.stderr


def test_disposable_rehearsal_script_uses_isolation_and_verify():
    script = REPO_ROOT / "scripts/ops/alembic_sev1_disposable_rehearsal.sh"
    text = script.read_text(encoding="utf-8")
    assert "alembic_sev1_isolation.py" in text
    assert "alembic_sev1_rehearsal_verify.py" in text
    assert "alembic_sev1_rehearsal_evidence.py" in text
    assert "alembic_sev1_fingerprints_cli.py" in text
    assert "REHEARSAL_FAIL_STAGE" in text or "fail_and_exit" in text
    assert "REHEARSAL_ATTESTED_DATA_DIRECTORY" in text
    assert "REHEARSAL_ATTESTED_INSTANCE_ID" in text


def test_synthetic_rehearsal_script_exists():
    script = REPO_ROOT / "scripts/ops/alembic_sev1_synthetic_rehearsal.sh"
    text = script.read_text(encoding="utf-8")
    assert "SYNTHETIC_REHEARSAL_RESULT.json" in text
    assert "alembic_sev1_synthetic_bootstrap.py" in text
    assert "REHEARSAL_KIND=synthetic" in text


def _docker_daemon_available() -> bool:
    return shutil.which("docker") is not None and Path("/var/run/docker.sock").exists()


def test_staging_dockerfile_has_build_time_hero_sha_integrity():
    text = DOCKERFILE_STAGING.read_text(encoding="utf-8")
    assert "hero_design_r0.sha256" in text
    assert "hero_pack_sha_mismatch" in text or "hashlib.sha256" in text


def test_build_staging_backend_context_excludes_frontend_includes_seed():
    ctx_script = REPO_ROOT / "scripts/ops/build_staging_backend_deploy_context.sh"
    with tempfile.TemporaryDirectory() as tmp:
        ctx = subprocess.check_output(["bash", str(ctx_script), tmp], text=True).strip()
        assert not (Path(ctx) / "frontend").exists()
        seed = Path(ctx) / "app" / "data" / "seeds" / "hero_design_r0.json"
        assert hashlib.sha256(seed.read_bytes()).hexdigest() == EXPECTED_R0_SHA


def test_staging_backend_image_contains_pinned_hero_pack():
    if os.environ.get("KARZAR_STAGING_DOCKER_PROOF", "").strip() != "1":
        pytest.skip("set KARZAR_STAGING_DOCKER_PROOF=1 to run staging Dockerfile build (VPS/isolated)")
    if not _docker_daemon_available():
        pytest.skip("docker daemon not available")
    proof = REPO_ROOT / "scripts/ops/staging_backend_docker_proof.sh"
    subprocess.run(["bash", str(proof)], check=True, cwd=REPO_ROOT)


def test_entrypoint_run_migrations_gate_documented_in_script():
    text = (REPO_ROOT / "scripts/ops/karzar_alembic_revision_inspect.py").read_text(encoding="utf-8")
    assert "authorized_upgrade_requires_RUN_MIGRATIONS=1" in text
    assert "missing_KARZAR_EXPECTED_ALEMBIC_HEAD" in text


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
                bbp = await conn.fetchval(
                    "SELECT to_regclass('public.brand_price_operations')",
                )
                attr = await conn.fetchval(
                    "SELECT COUNT(*)::int FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name='orders' "
                    "AND column_name='acquisition_source'",
                )
                if expected_rev == "d2e3f4a5b6c7":
                    assert ast is not None
                    assert hero is None
                    assert bbp is None
                    assert attr == 0
                elif expected_rev == CURRENT_HEAD:
                    assert ast is not None
                    assert hero is not None
                    assert bbp is not None
                    assert attr == 1
            finally:
                await conn.close()

        _run_alembic(db_name, "upgrade", "a3f410b5c6d7")
        _run_alembic(db_name, "upgrade", "d2e3f4a5b6c7")
        asyncio.run(assert_state("d2e3f4a5b6c7"))
        _run_alembic(db_name, "upgrade", "head")
        asyncio.run(assert_state(CURRENT_HEAD))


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

        assert asyncio.run(read_rev()) == CURRENT_HEAD


@requires_postgres
def test_h8i9_stub_upgrade_to_final_head():
    """Database already at PR563 integration merge before SEV1 final merge."""
    with disposable_migration_database() as db_name:
        _run_alembic(db_name, "upgrade", ADMIN_V2_MERGE)

        async def read_rev() -> str:
            conn = await connect_disposable(db_name)
            try:
                return await conn.fetchval("SELECT version_num FROM alembic_version")
            finally:
                await conn.close()

        assert asyncio.run(read_rev()) == ADMIN_V2_MERGE
        _run_alembic(db_name, "upgrade", "head")
        assert asyncio.run(read_rev()) == CURRENT_HEAD


@requires_postgres
def test_fresh_database_upgrade_to_final_is_idempotent():
    with disposable_migration_database() as db_name:
        _run_alembic(db_name, "upgrade", "head")

        async def snapshot() -> tuple[str, int]:
            conn = await connect_disposable(db_name)
            try:
                rev = await conn.fetchval("SELECT version_num FROM alembic_version")
                products = await conn.fetchval(
                    "SELECT COUNT(*)::int FROM products WHERE deleted_at IS NULL",
                )
                return rev, products
            finally:
                await conn.close()

        rev1, products1 = asyncio.run(snapshot())
        assert rev1 == CURRENT_HEAD
        _run_alembic(db_name, "upgrade", "head")
        rev2, products2 = asyncio.run(snapshot())
        assert rev2 == CURRENT_HEAD
        assert products2 == products1
