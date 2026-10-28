"""CLI for Alembic SEV1 rehearsal fingerprint snapshots."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.alembic_sev1_fingerprints import collect_rehearsal_before_snapshot  # noqa: E402
from scripts.ops.alembic_sev1_pg import PgTarget  # noqa: E402


def _target() -> PgTarget:
    return PgTarget(
        host=os.environ["TARGET_PGHOST"].strip(),
        port=os.environ["TARGET_PGPORT"].strip(),
        user=os.environ["TARGET_PGUSER"].strip(),
        password=os.environ["TARGET_PGPASSWORD"],
        database=os.environ["REHEARSE_DB"].strip(),
    )


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd != "collect-before":
        print("usage: collect-before", file=sys.stderr)
        return 2
    snapshot = collect_rehearsal_before_snapshot(_target())
    for key in sorted(snapshot):
        print(f"{key}={snapshot[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
