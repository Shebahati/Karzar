"""Unit tests for BBP disposable PostgreSQL guards (no live server required)."""

from __future__ import annotations

import asyncio
import os
import uuid

import asyncpg
import pytest

from tests import brand_bulk_pricing_disposable_db as disposable
from tests.brand_bulk_pricing_disposable_db import (
    assert_disposable_database_name,
    assert_disposable_postgres_environment,
)


def test_disposable_name_rejects_live_db_names():
    with pytest.raises(RuntimeError, match="karzar_staging"):
        assert_disposable_database_name("karzar_staging")


def test_disposable_name_requires_prefix():
    with pytest.raises(RuntimeError, match="karzar_bbp_conc"):
        assert_disposable_database_name("karzar_bbp_conc_nothex")


def test_environment_gate_requires_explicit_flags(monkeypatch):
    monkeypatch.delenv("KARZAR_RUN_BBP_PG_CONCURRENCY", raising=False)
    monkeypatch.delenv("KARZAR_BBP_DISPOSABLE_PG_ALLOWED", raising=False)
    with pytest.raises(RuntimeError, match="KARZAR_RUN_BBP_PG_CONCURRENCY"):
        assert_disposable_postgres_environment()


def test_environment_rejects_live_plane(monkeypatch):
    monkeypatch.setenv("KARZAR_RUN_BBP_PG_CONCURRENCY", "1")
    monkeypatch.setenv("KARZAR_BBP_DISPOSABLE_PG_ALLOWED", "1")
    monkeypatch.setenv("KARZAR_BBP_DISPOSABLE_PG_SENTINEL", "karzar-ci-disposable-pg-v1")
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.delenv("KARZAR_DATA_PLANE", raising=False)
    monkeypatch.setenv("POSTGRES_DB", "karzar_ci")
    monkeypatch.setenv("POSTGRES_SERVER", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_USER", "postgres")
    with pytest.raises(RuntimeError, match="live"):
        assert_disposable_postgres_environment()


def test_environment_rejects_non_ci_endpoint(monkeypatch):
    monkeypatch.setenv("KARZAR_RUN_BBP_PG_CONCURRENCY", "1")
    monkeypatch.setenv("KARZAR_BBP_DISPOSABLE_PG_ALLOWED", "1")
    monkeypatch.setenv("KARZAR_BBP_DISPOSABLE_PG_SENTINEL", "karzar-ci-disposable-pg-v1")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("KARZAR_DATA_PLANE", "development")
    monkeypatch.setenv("POSTGRES_DB", "karzar_ci")
    monkeypatch.setenv("POSTGRES_SERVER", "db")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_USER", "postgres")
    with pytest.raises(RuntimeError, match="ci-postgres"):
        assert_disposable_postgres_environment()


# These tests use only the same explicitly guarded disposable PostgreSQL server
# as the concurrency suite. The pure name test also runs without PostgreSQL.
requires_disposable_pg = pytest.mark.skipif(
    os.environ.get("KARZAR_RUN_BBP_PG_CONCURRENCY") != "1",
    reason="requires the guarded disposable PostgreSQL CI environment",
)


def test_disposable_name_rejects_trailing_newline():
    with pytest.raises(RuntimeError, match="name must match"):
        assert_disposable_database_name("karzar_bbp_conc_123456abcdef\n")


def _random_disposable_name():
    return f"karzar_bbp_conc_{uuid.uuid4().hex[:12]}"


async def _present(name):
    await disposable._verify_server_identity()
    conn = await asyncpg.connect(**disposable._pg_connect_kwargs("postgres"))
    try:
        return await conn.fetchval("SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname=$1)", name)
    finally:
        await conn.close()


@requires_disposable_pg
def test_template_rejects_non_disposable_and_missing_source():
    with pytest.raises(RuntimeError, match="live database"):
        with disposable.disposable_bbp_database(template_db="template1"):
            pytest.fail("system template unexpectedly accepted")
    missing = _random_disposable_name()
    assert not asyncio.run(_present(missing))
    with pytest.raises(RuntimeError, match="must exist and disallow connections"):
        with disposable.disposable_bbp_database(template_db=missing):
            pytest.fail("missing template unexpectedly accepted")


@requires_disposable_pg
def test_template_rejects_unsealed_and_self_source():
    with disposable.disposable_bbp_database() as source:
        with pytest.raises(RuntimeError, match="must exist and disallow connections"):
            with disposable.disposable_bbp_database(template_db=source):
                pytest.fail("unsealed template unexpectedly accepted")
        with pytest.raises(RuntimeError, match="Invalid disposable BBP template name"):
            asyncio.run(disposable._create_database(source, template_db=source))


@requires_disposable_pg
def test_template_rejects_active_connection_and_then_seals():
    with disposable.disposable_bbp_database() as source:
        async def verify():
            conn = await asyncpg.connect(**disposable._pg_connect_kwargs(source))
            try:
                with pytest.raises(RuntimeError, match="still has active connections"):
                    await disposable.seal_bbp_template_database(source)
            finally:
                await conn.close()
            await disposable.seal_bbp_template_database(source)
            with pytest.raises(asyncpg.PostgresError) as exc:
                await asyncpg.connect(**disposable._pg_connect_kwargs(source))
            assert exc.value.sqlstate == "55000"
        asyncio.run(verify())


@requires_disposable_pg
def test_template_copies_are_independent():
    async def execute(name, sql):
        conn = await asyncpg.connect(**disposable._pg_connect_kwargs(name))
        try:
            return await conn.fetchval(sql)
        finally:
            await conn.close()
    with disposable.disposable_bbp_database() as source:
        asyncio.run(execute(source, "CREATE TABLE bbp_clone_probe (value integer NOT NULL)"))
        asyncio.run(execute(source, "INSERT INTO bbp_clone_probe VALUES (7)"))
        asyncio.run(disposable.seal_bbp_template_database(source))
        with disposable.disposable_bbp_database(template_db=source) as a:
            with disposable.disposable_bbp_database(template_db=source) as b:
                assert len({source, a, b}) == 3
                assert asyncio.run(execute(a, "SELECT value FROM bbp_clone_probe")) == 7
                assert asyncio.run(execute(b, "SELECT value FROM bbp_clone_probe")) == 7
                asyncio.run(execute(a, "UPDATE bbp_clone_probe SET value=9"))
                assert asyncio.run(execute(a, "SELECT value FROM bbp_clone_probe")) == 9
                assert asyncio.run(execute(b, "SELECT value FROM bbp_clone_probe")) == 7
        assert not asyncio.run(_present(a)) and not asyncio.run(_present(b))
    assert not asyncio.run(_present(source))


@requires_disposable_pg
def test_template_cleanup_after_exception():
    with pytest.raises(ValueError, match="synthetic test failure"):
        with disposable.disposable_bbp_database() as source:
            asyncio.run(disposable.seal_bbp_template_database(source))
            with disposable.disposable_bbp_database(template_db=source) as clone:
                raise ValueError("synthetic test failure")
    assert not asyncio.run(_present(clone))
    assert not asyncio.run(_present(source))
