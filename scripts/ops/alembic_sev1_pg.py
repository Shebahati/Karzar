"""Shared PostgreSQL helpers for Alembic SEV1 rehearsal scripts."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class PgTarget:
    host: str
    port: str
    user: str
    password: str
    database: str = "postgres"


class RehearsalPgError(Exception):
    pass


def psql(target: PgTarget, sql: str, *, database: str | None = None) -> str:
    db = database or target.database
    env = os.environ.copy()
    env["PGPASSWORD"] = target.password
    container = os.environ.get("REHEARSAL_PG_CONTAINER", "").strip()
    if container:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "-e",
                f"PGPASSWORD={target.password}",
                container,
                "psql",
                "-U",
                target.user,
                "-d",
                db,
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
    else:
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
                db,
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
        raise RehearsalPgError(proc.stderr.strip() or proc.stdout.strip())
    return (proc.stdout or "").strip()
