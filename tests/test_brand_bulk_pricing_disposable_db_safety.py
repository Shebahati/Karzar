"""Unit tests for BBP disposable PostgreSQL guards (no live server required)."""

from __future__ import annotations

import pytest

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
