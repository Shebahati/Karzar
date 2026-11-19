#!/usr/bin/env python3
"""PR598 Nov19 exact 542-row release SQL FILE PREPARATION ONLY.

Requires a SEPARATE explicit owner release JSON, exact Nov19 source receipt,
exact rebased cohort files, and a clean PR branch. No DB/SSH/Docker access,
no SQL execution, no production apply, no merge and no deployment.
A commit-bearing SQL file requires authorize_production_apply=true in the
separate owner release; a rollback additionally requires separate approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import legacy9_migration as legacy
import legacy9_step9_prepare_release_review as review
from legacy9_rollback import render_rollback_sql


def gate(ok: bool, code: str) -> None:
    if not ok:
        raise legacy.GateError("pr598_release_sql_" + code)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(mode: str, fresh: Path, rebased: Path,
        owner_release: Path, output: Path) -> dict:
    gate(mode in {"prepare-validate", "prepare-apply", "prepare-rollback"},
         "bad_mode")
    gate(not output.exists(), "output_exists")
    gate(owner_release.is_file(), "owner_release_missing")
    repo = Path(__file__).resolve().parents[2]
    cohort = review.verify(repo, fresh, rebased)
    release_source = json.loads(owner_release.read_text(encoding="utf-8"))
    # The pending review template must NEVER be promoted automatically.
    gate(release_source.get("schema") == "PR598_NOV19_OWNER_RELEASE_TEMPLATE_V1"
         and release_source.get("release_scope") == "PR598_CURRENT_542_ONLY"
         and release_source.get("source_pr_head") == review.SOURCE_HEAD
         and release_source.get("source_snapshot_time") == review.SNAPSHOT_TIME,
         "release_provenance_missing")
    gate(release_source.get("approval_status") == "OWNER_APPROVED",
         "independent_owner_release_not_approved")
    gate(release_source.get("proposals_sha256") == cohort.proposals_sha256,
         "category_proposal_SHA_drift")
    if mode != "prepare-apply":
        gate(release_source.get("authorize_production_apply") is False,
             "nonapply_requires_apply_false")
    moves, cats, approved = legacy.load_owner_release(
        cohort, owner_release, require_commit=mode == "prepare-apply",
    )
    gate(len(moves) == 542 and len(cats) == 17,
         "unexpected_move_or_category_count")
    gate({p["product_id"] for p in moves} == {
        p["product_id"] for p in cohort.plan if p["decision"] in legacy.MOVE_STATUSES
    }, "release_id_allowlist_mismatch")

    if mode == "prepare-rollback":
        gate(approved.get("authorize_production_rollback") is True,
             "separate_rollback_authorization_missing")
        sql = render_rollback_sql(cohort, moves, cats, approved)
        filename = "PR598_542_OWNER_AUTHORIZED_ROLLBACK_NOT_EXECUTED.sql"
    else:
        gate(approved.get("authorize_production_rollback") is not True,
             "rollback_flag_not_allowed_during_forward")
        sql = legacy.render_sql(
            cohort, moves, cats, approved, commit=mode == "prepare-apply",
        )
        filename = ("PR598_542_OWNER_AUTHORIZED_APPLY_NOT_EXECUTED.sql"
                    if mode == "prepare-apply" else
                    "PR598_542_VALIDATE_ONLY_ROLLBACK_NOT_EXECUTED.sql")
        gate(sql.rstrip().endswith("COMMIT;" if mode == "prepare-apply"
                                 else "ROLLBACK;"), "unexpected_sql_finalizer")

    # All gates completed. Files are generated locally, NEVER executed.
    output.mkdir(parents=True, exist_ok=False)
    target = output / filename
    target.write_text(sql, encoding="utf-8")
    receipt = {
        "status": "PREPARED_NOT_EXECUTED",
        "mode": mode,
        "source_snapshot": review.SNAPSHOT_TIME,
        "products_reviewed": 1365,
        "moves": 542,
        "protected": 823,
        "new_categories": 17,
        "owner_release_sha256": sha(owner_release),
        "sql_filename": filename,
        "sql_sha256": sha(target),
        "sql_executed": False,
        "db_access": "NONE",
        "production_write": False,
        "production_apply_authorized_in_artifact":
            bool(approved.get("authorize_production_apply") is True),
    }
    (output / "PREPARED_NOT_EXECUTED_RECEIPT.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return receipt


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",
                   choices=["prepare-validate", "prepare-apply", "prepare-rollback"])
    p.add_argument("--fresh", type=Path, required=True)
    p.add_argument("--rebased", type=Path, required=True)
    p.add_argument("--owner-release", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    try:
        receipt = run(a.mode, a.fresh, a.rebased, a.owner_release, a.output)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        print("PR598_RELEASE_SQL_PREPARED_NOT_EXECUTED=PASS")
        return 0
    except (legacy.GateError, KeyError, ValueError, TypeError, OSError,
            json.JSONDecodeError) as exc:
        print("PR598_RELEASE_SQL_BLOCKED_NO_APPLY: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
