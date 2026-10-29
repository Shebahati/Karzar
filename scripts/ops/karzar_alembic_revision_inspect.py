"""Alembic revision inspection and container migration gate (SEV1)."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass

# Alembic revision IDs in this repository (alphanumeric, typically 12 chars).
REVISION_ID_PATTERN = re.compile(r"^[a-zA-Z0-9]{4,64}$")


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
    """Extract revision IDs from `alembic current` stdout (alphanumeric IDs)."""
    found: list[str] = []
    seen: set[str] = set()
    for line in stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("INFO"):
            continue
        for token in re.split(r"[\s(),]+", line):
            if not token or token in {"Rev", "head", "mergepoint", "branchpoint"}:
                continue
            if _is_revision_id(token) and token not in seen:
                seen.add(token)
                found.append(token)
    return tuple(found)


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
    if current != expected:
        raise RevisionInspectError(f"schema_mismatch:current={current}:expected={expected}")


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
