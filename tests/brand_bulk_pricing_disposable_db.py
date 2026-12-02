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
_DISPOSABLE_PG_PURPOSE = "brand_bulk_pricing_concurrency"
_CI_DISPOSABLE_SENTINEL = "karzar-ci-disposable-pg-v1"
_ALLOWED_ENDPOINT = frozenset({("127.0.0.1", "5432")})
_FORBIDDEN_SERVER_DATABASES = frozenset(
    {
        "karzar_db",
        "karzar_staging",
        "karzar_catalog_staging",
    }
)


def _expected_sentinel() -> str:
    value = (os.environ.get("KARZAR_BBP_DISPOSABLE_PG_SENTINEL") or "").strip()
    if not value:
        raise RuntimeError(
            "Refusing disposable BBP database mutation: set KARZAR_BBP_DISPOSABLE_PG_SENTINEL "
            f"(CI uses {_CI_DISPOSABLE_SENTINEL})",
        )
    return value


def _assert_ci_dedicated_endpoint() -> None:
    host = (os.environ.get("POSTGRES_SERVER") or "").strip()
    port = (os.environ.get("POSTGRES_PORT") or "").strip()
    if (host, port) not in _ALLOWED_ENDPOINT:
        raise RuntimeError(
            "Refusing disposable BBP database mutation: endpoint must be the dedicated "
            f"ci-postgres publish {sorted(_ALLOWED_ENDPOINT)} (got {host!r}:{port!r}).",
        )
    user = (os.environ.get("POSTGRES_USER") or "").strip()
    if user != "postgres":
        raise RuntimeError(
            f"Refusing disposable BBP setup: unexpected POSTGRES_USER={user!r} (expected CI postgres)",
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
    if not _DISPOSABLE_NAME.fullmatch(name):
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

    _assert_ci_dedicated_endpoint()


def _pg_connect_kwargs(database: str) -> dict[str, object]:
    return {
        "host": os.environ["POSTGRES_SERVER"],
        "port": os.environ["POSTGRES_PORT"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "database": database,
        "ssl": False,
    }


async def _assert_trusted_server_identity(conn: asyncpg.Connection) -> VerifiedPostgresIdentity:
    expected = _expected_sentinel()
    guard = await conn.fetchrow(
        """
        SELECT sentinel, provisioned_at
        FROM karzar_disposable_pg_guard
        WHERE purpose = $1
        """,
        _DISPOSABLE_PG_PURPOSE,
    )
    if guard is None or guard["sentinel"] != expected:
        raise RuntimeError(
            "Refusing disposable BBP database mutation: PostgreSQL disposable guard "
            f"sentinel mismatch (expected {expected!r}, got "
            f"{guard['sentinel'] if guard else None!r}).",
        )

    live_names = await conn.fetch("SELECT datname FROM pg_database WHERE datallowconn")
    present = {row["datname"] for row in live_names}
    overlap = present & _FORBIDDEN_SERVER_DATABASES
    if overlap:
        raise RuntimeError(
            "Refusing disposable BBP database mutation: server exposes live-like databases "
            f"{sorted(overlap)}",
        )

    row = await conn.fetchrow(
        """
        SELECT
            inet_server_addr()::text AS server_addr,
            version() AS server_version,
            current_setting('cluster_name', true) AS cluster_name
        """
    )
    if row is None:
        raise RuntimeError("Failed to read PostgreSQL server identity")
    version = row["server_version"] or ""
    if "PostgreSQL 15" not in version:
        raise RuntimeError(
            f"Refusing disposable BBP setup: expected PostgreSQL 15 ci-postgres image (got {version!r})",
        )
    host = (os.environ.get("POSTGRES_SERVER") or "").strip().lower()
    return VerifiedPostgresIdentity(
        host=host,
        port=os.environ["POSTGRES_PORT"],
        server_addr=row["server_addr"],
        server_version=version,
        cluster_name=row["cluster_name"],
    )


async def _verify_server_identity() -> VerifiedPostgresIdentity:
    assert_disposable_postgres_environment()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        return await _assert_trusted_server_identity(conn)
    finally:
        await conn.close()


async def _create_database(
    db_name: str, *, template_db: str | None = None
) -> VerifiedPostgresIdentity:
    assert_disposable_database_name(db_name)
    assert_disposable_postgres_environment()
    identity = await _verify_server_identity()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        if template_db is None:
            await conn.execute(f'CREATE DATABASE "{db_name}"')
        else:
            assert_disposable_database_name(template_db)
            if not _DISPOSABLE_NAME.fullmatch(template_db) or template_db == db_name:
                raise RuntimeError("Invalid disposable BBP template name")
            sealed = await conn.fetchval(
                "SELECT NOT datallowconn FROM pg_database WHERE datname=$1", template_db
            )
            if sealed is not True:
                raise RuntimeError("BBP template must exist and disallow connections")
            await conn.execute(f'CREATE DATABASE "{db_name}" TEMPLATE "{template_db}"')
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


async def seal_bbp_template_database(db_name: str) -> None:
    # Seal a freshly migrated disposable test database before cloning.
    assert_disposable_database_name(db_name)
    if not _DISPOSABLE_NAME.fullmatch(db_name):
        raise RuntimeError("Invalid disposable BBP template name")
    assert_disposable_postgres_environment()
    await _verify_server_identity()
    conn = await asyncpg.connect(**_pg_connect_kwargs("postgres"))
    try:
        if await conn.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE datname=$1", db_name
        ):
            raise RuntimeError("BBP template still has active connections")
        await conn.execute(f'ALTER DATABASE "{db_name}" WITH ALLOW_CONNECTIONS false')
        if await conn.fetchval(
            "SELECT NOT datallowconn FROM pg_database WHERE datname=$1", db_name
        ) is not True:
            raise RuntimeError("BBP template seal failed")
    finally:
        await conn.close()


@contextmanager
def disposable_bbp_database(*, template_db: str | None = None) -> Iterator[str]:
    """Create an isolated database; drop it on exit (even after failures)."""
    db_name = f"karzar_bbp_conc_{uuid.uuid4().hex[:12]}"
    identity = asyncio.run(_create_database(db_name, template_db=template_db))
    os.environ["KARZAR_BBP_LAST_PG_IDENTITY"] = (
        f"{identity.host}:{identity.port} addr={identity.server_addr} "
        f"sentinel={_expected_sentinel()} version={identity.server_version}"
    )
    try:
        yield db_name
    finally:
        asyncio.run(_drop_database(db_name))
