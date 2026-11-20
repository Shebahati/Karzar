#!/usr/bin/env python3
"""PR598: prepare the exact Nov19 542-move owner REVIEW candidate, offline only.

No SSH, database connection, SQL output, Git modification or production APPLY.
A pending template is NOT a production release authorization.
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
import legacy9_step9_fresh_rebase as frozen

BRANCH = "fix/issue-354-legacy9-taxonomy-resolution"
SOURCE_HEAD = "5a82529b1909b53b8f794238edf45e50e7d12eb7"
SNAPSHOT_TIME = "2026-11-19 08:42:51.472242+00"
EXPECTED_REBASE_SHA = {
    "01_REBASED_CURRENT_PRODUCTS.csv": "ec26309e443a1bbc8d2aa35f457c75d1330295aed107740400f041567fb8c553",
    "02_REBASED_PLAN_1365.csv": "e068dcc6bcb372e43a442c32c51a8d6aff51a7193ec03d7e114745b0b703211c",
    "03_REBASED_EVIDENCE_1365.csv": "6e837bff1f4f6844c0a9eb16b39c9c8a4babe86e605f8bdfa2e0ca09b4eece15",
    "04_REBASED_CATEGORIES_17.csv": "6cbf4eb0507fc9dab9545e264d33d5eda5b4ddb517fea609c9ed912bee298af5",
}


def gate(ok: bool, msg: str) -> None:
    if not ok:
        raise legacy.GateError("pr598_release_review_" + msg)


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       text=True, check=True, timeout=15)
    return r.stdout.strip()


def verify(repo: Path, fresh: Path, rebased: Path) -> legacy.Audit:
    gate(git(repo, "branch", "--show-current") == BRANCH, "wrong_branch")
    gate(not git(repo, "status", "--porcelain"), "dirty_worktree")
    # Older read-only evidence may be used only when its source commit belongs
    # to the current branch history; do not compare its SHA to the latest HEAD.
    r = subprocess.run(["git", "-C", str(repo), "merge-base",
                        "--is-ancestor", SOURCE_HEAD, "HEAD"],
                       capture_output=True, check=False, timeout=15)
    gate(r.returncode == 0, "source_head_not_ancestor")
    summary = read(fresh / "SUMMARY.json")
    proof = summary.get("read_only_proof") or {}
    gate(summary.get("status") == "BLOCKED_LIVE_DRIFT_NO_APPLY"
         and summary.get("mode") == "FRESH_LIVE_SINGLE_REPEATABLE_READ_READ_ONLY"
         and summary.get("pr") == 598 and summary.get("pr_head") == SOURCE_HEAD
         and summary.get("production_write") is False
         and summary.get("authorized_production_apply") is False,
         "source_readonly_receipt_invalid")
    gate(proof.get("database") == "karzar_staging"
         and proof.get("system_id") == frozen.SYSTEM_ID
         and proof.get("ssh_hostname") == "srv5944957438"
         and proof.get("transaction_read_only") == "on"
         and proof.get("isolation") == "repeatable read"
         and proof.get("snapshot_transaction_time") == SNAPSHOT_TIME,
         "source_db_identity_invalid")
    gate(summary.get("live_non_deleted_in_old_nine_categories") == 1365
         and summary.get("live_categories") == 135
         and summary.get("new_live_ids_in_old_categories") == 0
         and summary.get("row_drift_event_count") == 355
         and summary.get("category_semantic_drift_events") == 0
         and summary.get("candidate_new_leaf_collisions") == 0,
         "unexpected_live_census")
    source = summary.get("files_sha256") or {}
    gate(source == frozen.FRESH_SHA, "source_manifest_mismatch")
    for name, digest in frozen.FRESH_SHA.items():
        gate(sha(fresh / name) == digest, "source_file_SHA_" + name)

    manifest = read(rebased / "05_REBASE_MANIFEST.json")
    gate(manifest.get("status") == "REBASE_REVIEW_ONLY_NOT_RELEASE_READY"
         and manifest.get("source_sha256") == frozen.FRESH_SHA
         and manifest.get("file_sha256") == EXPECTED_REBASE_SHA
         and manifest.get("historical_rows") == 1385
         and manifest.get("current_rows") == 1365
         and manifest.get("approved_current_moves") == 542
         and manifest.get("protected_current") == 823
         and manifest.get("existing_moves") == 58
         and manifest.get("new_moves") == 484
         and manifest.get("new_category_proposals") == 17
         and manifest.get("production_apply_authorized") is False,
         "rebased_manifest_invalid")
    for name, digest in EXPECTED_REBASE_SHA.items():
        gate(sha(rebased / name) == digest, "rebased_file_SHA_" + name)

    cohort = legacy.audit(
        rebased / "01_REBASED_CURRENT_PRODUCTS.csv",
        fresh / "01_CURRENT_ALL_CATEGORIES.csv",
        rebased / "02_REBASED_PLAN_1365.csv",
        rebased / "03_REBASED_EVIDENCE_1365.csv",
        rebased / "04_REBASED_CATEGORIES_17.csv",
        require_baseline=False,
    )
    moves = [p for p in cohort.plan if p["decision"] in legacy.MOVE_STATUSES]
    gate(len(cohort.plan) == 1365 and len(moves) == 542
         and len(cohort.proposals) == 17,
         "audit_count_drift")
    gate(sum(p["decision"] == "MOVE_EXISTING_REVIEW" for p in moves) == 58
         and sum(p["decision"] == "MOVE_NEW_REVIEW" for p in moves) == 484,
         "move_distribution_drift")
    root = repo / "audit/taxonomy-legacy9-20261114/rebases/20261118"
    ledger_path = root / "owner_approved_550_review_only.json"
    gate(sha(ledger_path) == manifest.get("historical_ledger_sha256"),
         "owner_ledger_SHA_drift")
    ledger = read(ledger_path)
    gate(ledger.get("authorize_production_apply") is False
         and ledger.get("authorization") == "CLASSIFICATION_AND_DESIGN_ONLY",
         "unexpected_owner_ledger_authorization")
    exact_cats = {
        spec[0]: (spec[1], str(spec[2]), spec[3])
        for spec in ledger.get("new_categories", [])
    }
    gate(len(exact_cats) == 17 and all(
        exact_cats.get(c["code"]) ==
        (c["name_fa"], c["parent_existing_id"], c["slug"])
        for c in cohort.proposals
    ), "category_contract_mismatch")
    return cohort


def candidate(cohort: legacy.Audit) -> dict:
    moves = sorted(
        (p for p in cohort.plan if p["decision"] in legacy.MOVE_STATUSES),
        key=lambda p: int(p["product_id"]),
    )
    categories = sorted(cohort.proposals, key=lambda p: p["code"])
    return {
        "schema": "PR598_NOV19_OWNER_RELEASE_TEMPLATE_V1",
        "issue": 354, "pr": 598, "database": "karzar_staging",
        "release_scope": "PR598_CURRENT_542_ONLY",
        "source_pr_head": SOURCE_HEAD,
        "source_snapshot_time": SNAPSHOT_TIME,
        "plan_sha256": cohort.plan_sha256,
        "products_sha256": cohort.products_sha256,
        "categories_sha256": cohort.categories_sha256,
        "proposals_sha256": cohort.proposals_sha256,
        "approval_status": "PENDING_OWNER_RELEASE",
        "approval_reference": "KARZAR-LEGACY9-NOV19-REVIEW-CANDIDATE-NO-APPLY",
        "authorize_production_apply": False,
        "approved_move_count": 542,
        "approved_product_ids": [int(p["product_id"]) for p in moves],
        "approved_new_categories": [
            {"code": c["code"], "name_fa": c["name_fa"],
             "parent_id": int(c["parent_existing_id"]), "slug": c["slug"]}
            for c in categories
        ],
        "approve_policy_overrides": False,
    }


def run(repo: Path, fresh: Path, rebased: Path, output: Path) -> dict:
    gate(not output.exists(), "output_exists")
    a = verify(repo, fresh, rebased)
    template = candidate(a)
    # Exercise the exact production-target renderer IN MEMORY, ROLLBACK ONLY.
    # No SQL file is written, no database is opened, and this is not approval.
    moves = [p for p in a.plan if p["decision"] in legacy.MOVE_STATUSES]
    preview = legacy.render_sql(
        a, moves, template["approved_new_categories"], template, commit=False,
    )
    gate(preview.rstrip().endswith("ROLLBACK;")
         and "LEGACY9_TRANSACTION_GATES_PASS" in preview
         and not preview.rstrip().endswith("COMMIT;"),
         "validate_only_dry_render_failed")
    del preview
    # Confirm the candidate cannot be mistaken for an owner-approved release.
    gate(template["approval_status"] != "OWNER_APPROVED"
         and template["authorize_production_apply"] is False,
         "accidental_authorization")
    gate(len(set(template["approved_product_ids"])) == 542, "duplicate_move_id")
    receipt = {
        "status": "RELEASE_CANDIDATE_READY_FOR_OWNER_REVIEW_ONLY",
        "source_snapshot": SNAPSHOT_TIME,
        "source_pr_head": SOURCE_HEAD,
        "current_products": 1365,
        "planned_moves": 542,
        "protected": 823,
        "existing_destinations": 58,
        "new_destination_moves": 484,
        "new_categories": 17,
        "template_sha256": "",
        "validate_only_in_memory_dry_render": "PASS",
        "sql_emitted": False, "db_access": "NONE",
        "production_apply_authorized": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pr598-owner-review-", dir=output.parent) as t:
        tmp = Path(t)
        path = tmp / "OWNER_RELEASE_TEMPLATE_NO_APPLY.json"
        path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        receipt["template_sha256"] = sha(path)
        (tmp / "RELEASE_CANDIDATE_RECEIPT.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.rename(output)
    return receipt


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fresh", type=Path, required=True)
    p.add_argument("--rebased", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    repo = Path(__file__).resolve().parents[2]
    try:
        print(json.dumps(run(repo, args.fresh, args.rebased, args.output),
                         ensure_ascii=False, indent=2))
        print("PR598_RELEASE_CANDIDATE_REVIEW_ONLY=PASS")
        return 0
    except (legacy.GateError, KeyError, ValueError, OSError, TypeError,
            json.JSONDecodeError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired) as exc:
        print("PR598_RELEASE_CANDIDATE_BLOCKED_NO_APPLY: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
