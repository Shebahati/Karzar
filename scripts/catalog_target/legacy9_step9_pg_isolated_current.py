#!/usr/bin/env python3
"""PR598: reproduce the 2026-11-18 1,365-row review and test 542 moves in LOCAL PG16.

REVIEW/TEST ONLY. No production SQL emission, SSH, release authorization,
production database connections, Git mutations, merge or deployment.
The isolated PG runner starts PostgreSQL with --network none, tmpfs and NO ports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import legacy9_migration as legacy
import legacy9_step9_fresh_rebase as fresh_rebase
import legacy9_pg_isolated as isolated

EXPECTED_BRANCH = "fix/issue-354-legacy9-taxonomy-resolution"
FILES = (
    "01_REBASED_CURRENT_PRODUCTS.csv",
    "02_REBASED_PLAN_1365.csv",
    "03_REBASED_EVIDENCE_1365.csv",
    "04_REBASED_CATEGORIES_17.csv",
)


def gate(test: bool, code: str) -> None:
    if not test:
        raise legacy.GateError("fresh_542_pg16_" + code)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_worktree(repo: Path) -> None:
    result = subprocess.run(
        ["git", "-C", str(repo), "branch", "--show-current"],
        text=True, capture_output=True, timeout=15, check=True,
    )
    gate(result.stdout.strip() == EXPECTED_BRANCH, "wrong_branch")
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        text=True, capture_output=True, timeout=15, check=True,
    )
    gate(not status.stdout.strip(), "dirty_worktree")


def verify_rebased(rebased: Path, generated: Path, expected: dict) -> None:
    original = json.loads((rebased / "05_REBASE_MANIFEST.json").read_text(encoding="utf-8"))
    gate(original == expected, "manifest_mismatch")
    gate(expected.get("status") == "REBASE_REVIEW_ONLY_NOT_RELEASE_READY"
         and expected.get("production_apply_authorized") is False
         and expected.get("db_access") == "NONE"
         and expected.get("git_mutations") == "NONE"
         and expected.get("sql_emitted") is False
         and expected.get("historical_rows") == 1385
         and expected.get("current_rows") == 1365
         and expected.get("approved_current_moves") == 542
         and expected.get("protected_current") == 823
         and expected.get("existing_moves") == 58
         and expected.get("new_moves") == 484
         and expected.get("new_category_proposals") == 17,
         "unexpected_rebase_contract")
    gate(set(expected["file_sha256"]) == set(FILES), "file_manifest_keys")
    for name in FILES:
        digest = expected["file_sha256"][name]
        gate(sha(generated / name) == digest and sha(rebased / name) == digest,
             "rebase_csv_mismatch_" + name)


def run(repo: Path, baseline: Path, fresh: Path, rebased: Path, report: Path, image: str) -> dict:
    gate(not report.exists(), "report_already_exists")
    verify_worktree(repo)
    with tempfile.TemporaryDirectory(prefix="pr598-current-pg16-repro-") as tempdir:
        output = Path(tempdir) / "regenerated"
        receipt = fresh_rebase.run(repo, baseline, fresh, output)
        verify_rebased(rebased, output, receipt)
        cohort = legacy.audit(
            output / FILES[0], fresh / "01_CURRENT_ALL_CATEGORIES.csv",
            output / FILES[1], output / FILES[2], output / FILES[3],
            require_baseline=False,
        )
        gate(len(cohort.plan) == 1365, "wrong_sandbox_cohort")
        gate(sum(row["decision"] in legacy.MOVE_STATUSES for row in cohort.plan) == 542,
             "wrong_sandbox_move_count")
        gate(len(cohort.proposals) == 17, "wrong_sandbox_category_count")
        # Uses only the existing network-isolated, ephemeral sandbox runner.
        # Internal sandbox authorization never authorizes a production APPLY.
        result = isolated.run(
            output / FILES[0], fresh / "01_CURRENT_ALL_CATEGORIES.csv",
            report, image, audit_override=cohort,
        )
        gate(result.get("status") == "PASS"
             and result.get("moved") == 542
             and result.get("products") == 1365
             and result.get("new_categories_test_only") == 17
             and result.get("production_access") is False
             and result.get("production_write") is False
             and result.get("rebased_review_used") is True,
             "invalid_isolated_receipt")
        return result


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True,
                   help="Unmodified 2026-11-17 historical READ ONLY snapshot folder")
    p.add_argument("--fresh", type=Path, required=True,
                   help="Exact 2026-11-18 fresh READ ONLY snapshot folder")
    p.add_argument("--rebased", type=Path, required=True,
                   help="Previous successful 2026-11-18 offline rebase output folder")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--image", default="postgres:16-alpine",
                   choices=["postgres:16-alpine", "postgres:16-bookworm"])
    args = p.parse_args()
    try:
        result = run(root, args.baseline, args.fresh, args.rebased, args.report, args.image)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print("PR598_CURRENT_542_ISOLATED_PG16=PASS; PRODUCTION_WRITE=NONE")
        return 0
    except (legacy.GateError, OSError, KeyError, ValueError, TypeError, RuntimeError,
            AssertionError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        print("PR598_CURRENT_542_ISOLATED_PG16=BLOCKED_NO_APPLY: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
