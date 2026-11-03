"""Alembic revision inspection and container migration gate (SEV1)."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass

# Alembic revision IDs in this repository (12-char lowercase hex-style tokens).
REVISION_ID_PATTERN = re.compile(r"^[a-z0-9]{12}$", re.IGNORECASE)
# `alembic current` revision lines: rev id then optional Alembic parenthetical tags only.
ALEMBIC_CURRENT_LINE = re.compile(
    r"^([a-z0-9]{12})(?:\s+\((?:head|mergepoint|branchpoint)"
    r"(?:,\s*(?:head|mergepoint|branchpoint))*\))*\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RevisionInspection:
    revisions: tuple[str, ...]
    raw_output: str
    alembic_exit_code: int
    alembic_stderr: str


class RevisionInspectError(Exception):
    pass


def _is_revision_id(token: str) -> bool:
    return bool(REVISION_ID_PATTERN.match(token))


def parse_alembic_current_output(stdout: str) -> tuple[str, ...]:
    """Extract revision IDs from `alembic current` stdout.

    Ignores Alembic target identity banners, log lines, and narrative text.
    Only lines that look like Alembic revision rows (rev + optional tags) count.
    """
    found: list[str] = []
    seen: set[str] = set()
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("INFO"):
            continue
        match = ALEMBIC_CURRENT_LINE.match(stripped)
        if not match:
            continue
        rev = match.group(1).lower()
        if not _is_revision_id(rev) or rev in seen:
            continue
        seen.add(rev)
        found.append(rev)
    return tuple(found)


def _require_authorized_upgrade_database_binding(env: dict[str, str]) -> tuple[str, str]:
    """Require explicit Alembic DB env and exact binding before cluster attestation."""
    postgres_db = env.get("POSTGRES_DB", "").strip()
    expected_db = env.get("KARZAR_EXPECTED_POSTGRES_DB", "").strip()
    if not postgres_db:
        raise RevisionInspectError("missing_POSTGRES_DB")
    if not expected_db:
        raise RevisionInspectError("missing_KARZAR_EXPECTED_POSTGRES_DB")
    if postgres_db != expected_db:
        raise RevisionInspectError(
            "postgres_db_identity_mismatch:"
            f"POSTGRES_DB={postgres_db}:KARZAR_EXPECTED_POSTGRES_DB={expected_db}",
        )
    return postgres_db, expected_db


def _postgres_connection_params(env: dict[str, str]) -> dict[str, str | int]:
    postgres_db, _expected_db = _require_authorized_upgrade_database_binding(env)
    user = env.get("POSTGRES_USER", "").strip()
    password = env.get("POSTGRES_PASSWORD", "")
    host = env.get("POSTGRES_SERVER", "db").strip()
    port = env.get("POSTGRES_PORT", "5432").strip()
    if not user or not password:
        raise RevisionInspectError("missing_postgres_connection_env")
    try:
        port_int = int(port)
    except ValueError as exc:
        raise RevisionInspectError(f"invalid_POSTGRES_PORT:{port}") from exc
    return {
        "host": host,
        "port": port_int,
        "user": user,
        "password": password,
        "dbname": postgres_db,
    }


def verify_database_cluster_identity(*, env: dict[str, str]) -> None:
    """Fail-closed cluster attestation before any migration write."""
    expected_sid = env.get("KARZAR_EXPECTED_PRODUCTION_SID", "").strip()
    if not expected_sid:
        raise RevisionInspectError("missing_KARZAR_EXPECTED_PRODUCTION_SID")
    postgres_db, expected_db = _require_authorized_upgrade_database_binding(env)
    forbidden_sid = env.get("KARZAR_FORBIDDEN_PRODUCTION_SID", "").strip()
    if forbidden_sid and expected_sid == forbidden_sid:
        raise RevisionInspectError("expected_sid_matches_forbidden_production_cluster")

    params = _postgres_connection_params(env)

    try:
        import asyncio

        import asyncpg
    except ImportError as exc:
        raise RevisionInspectError("missing_asyncpg_for_cluster_verify") from exc

    async def _read_cluster() -> tuple[str, str]:
        conn = await asyncpg.connect(
            host=str(params["host"]),
            port=int(params["port"]),
            user=str(params["user"]),
            password=str(params["password"]),
            database=str(params["dbname"]),
        )
        try:
            sid = str(await conn.fetchval("SELECT system_identifier FROM pg_control_system()"))
            dbname = str(await conn.fetchval("SELECT current_database()"))
            return sid, dbname
        finally:
            await conn.close()

    try:
        sid, dbname = asyncio.run(_read_cluster())
    except RevisionInspectError:
        raise
    except Exception as exc:
        raise RevisionInspectError(f"database_connection_failed:{exc}") from exc

    if forbidden_sid and sid == forbidden_sid:
        raise RevisionInspectError("connected_to_forbidden_production_cluster")
    if sid != expected_sid:
        raise RevisionInspectError(
            f"cluster_system_identifier_mismatch:got={sid}:expected={expected_sid}",
        )
    if dbname != expected_db:
        raise RevisionInspectError(
            f"database_name_mismatch:got={dbname}:expected={expected_db}",
        )


def inspect_alembic_current(*, env: dict[str, str] | None = None) -> RevisionInspection:
    proc = subprocess.run(
        ["alembic", "current"],
        env=env or os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )
    revisions = parse_alembic_current_output(proc.stdout)
    if proc.returncode != 0:
        return RevisionInspection(
            revisions=revisions,
            raw_output=proc.stdout,
            alembic_exit_code=proc.returncode,
            alembic_stderr=proc.stderr.strip(),
        )
    return RevisionInspection(
        revisions=revisions,
        raw_output=proc.stdout,
        alembic_exit_code=0,
        alembic_stderr=proc.stderr.strip(),
    )


def verify_expected_head(
    inspection: RevisionInspection,
    *,
    expected: str,
) -> None:
    if inspection.alembic_exit_code != 0:
        raise RevisionInspectError(
            f"alembic_current_failed:exit={inspection.alembic_exit_code}:"
            f"{inspection.alembic_stderr or inspection.raw_output}",
        )
    if len(inspection.revisions) == 0:
        raise RevisionInspectError("alembic_current_empty:no_revision_rows")
    if len(inspection.revisions) > 1:
        raise RevisionInspectError(
            f"alembic_multiple_heads:{','.join(inspection.revisions)}",
        )
    current = inspection.revisions[0]
    if not _is_revision_id(expected):
        raise RevisionInspectError(f"expected_head_malformed:{expected}")
    expected_norm = expected.lower()
    if current != expected_norm:
        raise RevisionInspectError(f"schema_mismatch:current={current}:expected={expected_norm}")


def run_alembic_upgrade_head(*, env: dict[str, str] | None = None) -> None:
    proc = subprocess.run(
        ["alembic", "upgrade", "head"],
        env=env or os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RevisionInspectError(
            f"alembic_upgrade_failed:exit={proc.returncode}:{proc.stderr.strip() or proc.stdout.strip()}",
        )


def run_migration_gate(
    *,
    mode: str,
    expected_head: str,
    run_migrations: str,
    env: dict[str, str] | None = None,
) -> None:
    env = env or os.environ.copy()
    if mode == "recovery":
        print("Migration mode recovery: skipping alembic on boot (RUN_MIGRATIONS ignored).")
        return

    if mode == "normal":
        if run_migrations == "1":
            raise RevisionInspectError("normal_mode_forbids_RUN_MIGRATIONS=1")
        if not expected_head.strip():
            raise RevisionInspectError("missing_KARZAR_EXPECTED_ALEMBIC_HEAD")
        verify_expected_head(inspect_alembic_current(env=env), expected=expected_head.strip())
        print("Migration mode normal: alembic skipped; schema head verified.")
        return

    if mode == "authorized-upgrade":
        if run_migrations != "1":
            raise RevisionInspectError("authorized_upgrade_requires_RUN_MIGRATIONS=1")
        if not expected_head.strip():
            raise RevisionInspectError("missing_KARZAR_EXPECTED_ALEMBIC_HEAD")
        verify_database_cluster_identity(env=env)
        print("Applying database migrations (alembic upgrade head)...")
        run_alembic_upgrade_head(env=env)
        verify_expected_head(inspect_alembic_current(env=env), expected=expected_head.strip())
        return

    raise RevisionInspectError(f"unknown_KARZAR_MIGRATION_MODE:{mode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Karzar Alembic revision inspect / migration gate")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("inspect-current", help="Print current revision IDs (one per line)")

    verify = sub.add_parser("verify-expected", help="Exit 0 iff single current head matches --expected")
    verify.add_argument("--expected", required=True)

    gate = sub.add_parser("migration-gate", help="Run container migration policy gate")
    gate.add_argument("--mode", default=os.environ.get("KARZAR_MIGRATION_MODE", "recovery"))
    gate.add_argument(
        "--expected",
        default=os.environ.get("KARZAR_EXPECTED_ALEMBIC_HEAD", ""),
    )
    gate.add_argument(
        "--run-migrations",
        default=os.environ.get("RUN_MIGRATIONS", "0"),
    )

    args = parser.parse_args(argv)

    try:
        if args.command == "inspect-current":
            inspection = inspect_alembic_current()
            if inspection.alembic_exit_code != 0:
                print(inspection.alembic_stderr or inspection.raw_output, file=sys.stderr)
                return inspection.alembic_exit_code or 1
            for rev in inspection.revisions:
                print(rev)
            return 0

        if args.command == "verify-expected":
            verify_expected_head(inspect_alembic_current(), expected=args.expected)
            return 0

        if args.command == "migration-gate":
            run_migration_gate(
                mode=args.mode,
                expected_head=args.expected,
                run_migrations=args.run_migrations,
            )
            return 0
    except RevisionInspectError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
