"""Disposable PostgreSQL databases for brand bulk pricing concurrency tests only."""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import asyncpg
from app.core.data_plane import identity_from_mapping, live_db_denylist

_DISPOSABLE_NAME = re.compile(r"^karzar_bbp_conc_[a-f0-9]{12}$")
_LIVE_DB_BLOCKLIST = frozenset(
    {
        "karzar_db",
        "karzar_staging",
        "postgres",
        "template0",
        "template1",
    }
)
_ALLOWED_PG_HOSTS = frozenset(
    {
        "db",
        "localhost",
        "127.0.0.1",
        "postgres",
    }
)


@dataclass(frozen=True, slots=True)
class VerifiedPostgresIdentity:
    host: str
    port: str
    server_addr: str | None
    server_version: str
    cluster_name: str | None


def assert_disposable_database_name(name: str) -> None:
    if name in _LIVE_DB_BLOCKLIST:
        raise RuntimeError(f"Refusing brand bulk pricing test on live database '{name}'")
    if not _DISPOSABLE_NAME.match(name):
        raise RuntimeError(
            f"Refusing brand bulk pricing test on database '{name}'; "
            "name must match karzar_bbp_conc_<12 hex chars>",
        )


def _require_bbp_concurrency_gate() -> None:
    if os.environ.get("KARZAR_RUN_BBP_PG_CONCURRENCY") != "1":
        raise RuntimeError(
            "Refusing disposable BBP database mutation: set KARZAR_RUN_BBP_PG_CONCURRENCY=1",
        )
    if os.environ.get("KARZAR_BBP_DISPOSABLE_PG_ALLOWED") != "1":
        raise RuntimeError(
            "Refusing disposable BBP database mutation: set KARZAR_BBP_DISPOSABLE_PG_ALLOWED=1",
        )


def assert_disposable_postgres_environment() -> None:
    """Fail closed before CREATE/DROP DATABASE against an unproven server."""
    _require_bbp_concurrency_gate()

    app_env = (os.environ.get("APP_ENV") or "development").strip().lower()
    if app_env in {"production", "prod"}:
        raise RuntimeError(f"Refusing BBP disposable DB setup with APP_ENV={app_env!r}")

    identity = identity_from_mapping(os.environ)
    if identity.data_plane == "live":
        raise RuntimeError(
            "Refusing BBP disposable DB setup: KARZAR_DATA_PLANE resolves to live",
        )

    admin_db = (os.environ.get("POSTGRES_DB") or "").strip()
    if admin_db.lower() in live_db_denylist(
        extra=os.environ.get("KARZAR_LIVE_DB_DENYLIST"),
    ):
        raise RuntimeError(
            f"Refusing BBP disposable DB setup: POSTGRES_DB={admin_db!r} is a live database name",
        )

    host = (os.environ.get("POSTGRES_SERVER") or "").strip().lower()
    if host not in _ALLOWED_PG_HOSTS:
        raise RuntimeError(
            f"Refusing BBP disposable DB setup: POSTGRES_SERVER={host!r} is not an "
            f"authorized isolated host ({', '.join(sorted(_ALLOWED_PG_HOSTS))})",
        )


def _pg_connect_kwargs(database: str) -> dict[str, object]:
    return {
        "host": os.environ["POSTGRES_SERVER"],
        "port": os.environ["POSTGRES_PORT"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "database": database,
        "ssl": False,
    }


async def _verify_server_identity() -> VerifiedPostgresIdentity:
    assert_disposable_postgres_environment()
    host = (os.environ.get("POSTGRES_SERVER") or "").strip().lower()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        row = await conn.fetchrow(
            """
            SELECT
                inet_server_addr()::text AS server_addr,
                version() AS server_version,
                current_setting('cluster_name', true) AS cluster_name
            """
        )
    finally:
        await conn.close()
    if row is None:
        raise RuntimeError("Failed to read PostgreSQL server identity")
    return VerifiedPostgresIdentity(
        host=host,
        port=os.environ["POSTGRES_PORT"],
        server_addr=row["server_addr"],
        server_version=row["server_version"],
        cluster_name=row["cluster_name"],
    )


async def _create_database(db_name: str) -> VerifiedPostgresIdentity:
    assert_disposable_database_name(db_name)
    assert_disposable_postgres_environment()
    identity = await _verify_server_identity()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        await conn.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        await conn.close()
    return identity


async def _drop_database(db_name: str) -> None:
    assert_disposable_database_name(db_name)
    assert_disposable_postgres_environment()
    await _verify_server_identity()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)')
    finally:
        await conn.close()


@contextmanager
def disposable_bbp_database() -> Iterator[str]:
    """Create an isolated database; drop it on exit (even after failures)."""
    db_name = f"karzar_bbp_conc_{uuid.uuid4().hex[:12]}"
    identity = asyncio.run(_create_database(db_name))
    os.environ["KARZAR_BBP_LAST_PG_IDENTITY"] = (
        f"{identity.host}:{identity.port} addr={identity.server_addr} "
        f"version={identity.server_version}"
    )
    try:
        yield db_name
    finally:
        asyncio.run(_drop_database(db_name))
