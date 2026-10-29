"""Write disposable rehearsal evidence JSON (truthful failure + cleanup status)."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _path() -> Path:
    return Path(
        os.environ.get(
            "REHEARSAL_EVIDENCE_PATH",
            "audit/alembic-sev1-reconciliation-20261028/DISPOSABLE_REHEARSAL_RESULT.json",
        ),
    )


def write_payload(payload: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload.setdefault("timestamp_utc", datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"))
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))


def write_failed(*, stage: str, error: str, cleanup_error: str = "") -> int:
    payload: dict[str, Any] = {
        "status": "DISPOSABLE_REHEARSAL_FAILED",
        "stage": stage,
        "error": error,
    }
    db = os.environ.get("REHEARSE_DB", "").strip()
    if db:
        payload["database"] = db
    if cleanup_error:
        payload["cleanup_error"] = cleanup_error
    isolation = os.environ.get("REHEARSAL_ISOLATION_PROOF_JSON", "").strip()
    if isolation:
        try:
            payload["isolation_proof"] = json.loads(isolation)
        except json.JSONDecodeError:
            payload["isolation_proof_raw"] = isolation
    write_payload(payload)
    return 1


def write_completed(result: dict[str, Any]) -> int:
    result = dict(result)
    result["status"] = "DISPOSABLE_REHEARSAL_COMPLETED"
    write_payload(result)
    return 0


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fail":
        return write_failed(
            stage=os.environ.get("REHEARSAL_FAIL_STAGE", "unknown"),
            error=os.environ.get("REHEARSAL_FAIL_REASON", "unknown"),
            cleanup_error=os.environ.get("REHEARSAL_CLEANUP_ERROR", ""),
        )
    print("usage: fail", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
