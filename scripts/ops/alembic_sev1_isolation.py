"""Fail-closed isolation gates for Alembic SEV1 disposable restore rehearsal."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass

# CR-011 live plane (owner-attested). Rehearsal MUST NOT target this cluster.
LIVE_PG_SYSTEM_IDENTIFIER = "7664189378775347234"
LIVE_PRIMARY_DATABASE_NAME = "karzar_staging"

FORBIDDEN_CONTAINER_NAME_SUBSTRINGS = (
    "lathe_postgres",
    "karzar_staging",
)


@dataclass(frozen=True)
class PgTarget:
    host: str
    port: str
    user: str
    password: str


class RehearsalIsolationError(Exception):
    pass


def _psql(target: PgTarget, database: str, sql: str) -> str:
    env = os.environ.copy()
    env["PGPASSWORD"] = target.password
    proc = subprocess.run(
        [
            "psql",
            "-h",
            target.host,
            "-p",
            target.port,
            "-U",
            target.user,
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-c",
            sql,
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RehearsalIsolationError(
            f"psql_failed:{proc.stderr.strip() or proc.stdout.strip()}",
        )
    return (proc.stdout or "").strip()


def fetch_system_identifier(target: PgTarget) -> str:
    return _psql(target, "postgres", "SELECT system_identifier::text FROM pg_control_system();")


def fetch_data_directory(target: PgTarget) -> str:
    return _psql(target, "postgres", "SHOW data_directory;")


def assert_rehearsal_target_isolated(target: PgTarget) -> dict[str, str]:
    """Verify target is a dedicated disposable instance, not the live cluster."""
    if os.environ.get("REHEARSAL_DEDICATED_PG", "").strip() != "1":
        raise RehearsalIsolationError("missing_REHEARSAL_DEDICATED_PG=1")

    attested = os.environ.get("REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER", "").strip()
    if not attested:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER")

    attested_data_dir = os.environ.get("REHEARSAL_ATTESTED_DATA_DIRECTORY", "").strip()
    if not attested_data_dir:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_DATA_DIRECTORY")

    attested_instance = os.environ.get("REHEARSAL_ATTESTED_INSTANCE_ID", "").strip()
    if not attested_instance:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_INSTANCE_ID")

    if attested == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("attested_identifier_is_live_plane")

    live_marker = os.environ.get("REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER", LIVE_PG_SYSTEM_IDENTIFIER).strip()
    if attested == live_marker:
        raise RehearsalIsolationError("attested_identifier_matches_forbidden_live_marker")

    system_id = fetch_system_identifier(target)
    if system_id == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("target_system_identifier_is_live_plane")

    if system_id != attested:
        raise RehearsalIsolationError(
            f"attested_system_identifier_mismatch:attested={attested}:actual={system_id}",
        )

    container_ref = os.environ.get("REHEARSAL_PG_CONTAINER", "").strip()
    if container_ref:
        for needle in FORBIDDEN_CONTAINER_NAME_SUBSTRINGS:
            if needle in container_ref.lower():
                raise RehearsalIsolationError(f"forbidden_rehearsal_container:{container_ref}")

    # Never attach rehearsal to the live primary database name on any cluster sharing live id.
    if system_id == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("live_cluster_detected_after_system_query")

    live_db_exists = _psql(
        target,
        "postgres",
        f"SELECT 1 FROM pg_database WHERE datname = '{LIVE_PRIMARY_DATABASE_NAME}' LIMIT 1;",
    )
    if live_db_exists == "1" and system_id == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("live_database_name_on_live_cluster")

    data_directory = fetch_data_directory(target)
    if data_directory.rstrip("/") != attested_data_dir.rstrip("/"):
        raise RehearsalIsolationError(
            f"attested_data_directory_mismatch:attested={attested_data_dir}:actual={data_directory}",
        )

    return {
        "system_identifier": system_id,
        "attested_system_identifier": attested,
        "attested_instance_id": attested_instance,
        "data_directory": data_directory,
        "attested_data_directory": attested_data_dir,
        "host": target.host,
        "port": target.port,
    }


def main() -> int:
    try:
        target = PgTarget(
            host=os.environ["TARGET_PGHOST"].strip(),
            port=os.environ["TARGET_PGPORT"].strip(),
            user=os.environ["TARGET_PGUSER"].strip(),
            password=os.environ["TARGET_PGPASSWORD"],
        )
        proof = assert_rehearsal_target_isolated(target)
        for key, value in proof.items():
            print(f"{key}={value}")
        return 0
    except RehearsalIsolationError as exc:
        print(f"REHEARSAL_ISOLATION_FAILED:{exc}", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"REHEARSAL_ISOLATION_FAILED:missing_env:{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
