#!/usr/bin/env python3
"""PR598 owner-approved Step-9 REVIEW overlay; no live DB or Git mutations.

The 1,385 frozen historical rows remain untouched. First validate their full
identity/category/name-hash against a supplied read-only snapshot using the
original legacy9_migration.audit(); then build a NEW in-memory, content-bound
plan for the 550 explicitly approved row decisions and 835 preserved rows.
This module NEVER grants production APPLY approval or executes SQL.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import legacy9_migration as legacy


EXPECTED_MAPPING_SHA256 = "0b2d0c7805c95b3d4f93853f2f6bf8570169eda655b9bb7bd5ae85364b181c09"
EXPECTED_CATEGORIES_SHA256 = "41efb0b1006fa3ba34461d84007fa5c93d4fc69e6ae968d00a60bbdcf658230c"
EXPECTED_SOURCE_DECISIONS = {"HOLD": 274, "MOVE_EXISTING_REVIEW": 20, "MOVE_NEW_REVIEW": 256}
EXPECTED_PROTECTED = {
    "KEEP": 377, "KEEP_REVIEW": 2, "HOLD": 93,
    "HOLD_POLICY": 262, "MOVE_NEW_REVIEW": 101,
}
EXPECTED_CODE_COUNTS = {
    "CUT_ANNULAR": 135, "TOOL_DRILL_CHUCK": 84, "TOOL_DRILL_ARBOR": 21,
    "CUT_COUNTERSINK": 2, "CUT_SPOT_DRILL": 1, "IND_CLEANER": 1,
    "TOOL_TAP_HOLDER": 54, "TOOL_TAP_COLLET_HEAD": 61,
    "TOOL_DRILL_CHUCK_ACCESSORY": 20, "TOOL_INDEPENDENT_C_COLLET": 35,
    "TOOL_COLLET_SERVICE_PART": 8, "TOOL_CNC_DRILL_CHUCK": 32,
    "TOOL_NT_COLLET_HOLDER": 10, "IND_MACHINE_COOLANT_NOZZLE": 6,
    "TOOL_FACE_MILL_HOLDER": 5, "TOOL_PULL_STUD_ACCESSORY": 5,
    "MAG_DRILL_PILOT_PINS": 12,
}
EXPECTED_EXISTING_COUNTS = {"existing:41": 1, "existing:36": 6, "existing:117": 7,
    "existing:120": 6, "existing:13": 17, "existing:14": 7,
    "existing:17": 10, "existing:19": 4}


def insist(predicate: bool, code: str) -> None:
    if not predicate:
        raise legacy.GateError("step9_review_" + code)


def digest(obj: object) -> str:
    return hashlib.sha256(json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def expand_ranges(value: str) -> list[int]:
    insist(isinstance(value, str) and bool(value), "empty_range")
    ids: list[int] = []
    for part in value.split(","):
        part = part.strip()
        match = re.fullmatch(r"(\d+)-(\d+)", part)
        if match:
            start, end = (int(i) for i in match.groups())
            insist(0 < start <= end and end - start <= 200, "invalid_range")
            ids.extend(range(start, end + 1))
        else:
            insist(bool(re.fullmatch(r"[1-9]\d*", part)), "invalid_id")
            ids.append(int(part))
    return ids


def review_overlay(base: legacy.Audit, ledger_path: Path) -> legacy.Audit:
    """Requires an already PASSed frozen 1,385-row identity audit of read-only data."""
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    insist(ledger.get("schema") == "KARZAR_PR598_REVIEW_ONLY_CLASSIFICATION_LEDGER_V1",
           "wrong_schema")
    insist(ledger.get("issue") == 354 and ledger.get("pr") == 598,
           "wrong_issue")
    insist(ledger.get("historical_head") ==
           "a861dfd337d135eab266311b527abe0fc69fbe94",
           "wrong_historical_head")
    insist(ledger.get("authorization") == "CLASSIFICATION_AND_DESIGN_ONLY"
           and ledger.get("authorize_production_apply") is False
           and ledger.get("approve_policy_overrides") is False,
           "production_authorization_not_permitted")
    insist(ledger.get("expected_mapping_sha256") == EXPECTED_MAPPING_SHA256
           and ledger.get("expected_category_list_sha256") == EXPECTED_CATEGORIES_SHA256,
           "expected_digest_changed")
    assert_expected = {"expected_approved": 550, "expected_existing": 58,
                       "expected_new": 492, "expected_protected": 835}
    insist(all(ledger.get(key) == val for key, val in assert_expected.items()),
           "expected_counts_changed")
    ranges = ledger.get("approved_ranges")
    insist(isinstance(ranges, dict) and bool(ranges), "invalid_ranges")
    targets: dict[int, str] = {}
    for code, spec in ranges.items():
        for pid in expand_ranges(spec):
            insist(pid not in targets, "duplicate_approved_product_id")
            targets[pid] = code
    insist(len(targets) == 550 and set(targets) <=
           {int(row["product_id"]) for row in base.plan}, "missing_approved_id")
    canon = {str(pid): targets[pid] for pid in sorted(targets)}
    insist(digest(canon) == EXPECTED_MAPPING_SHA256, "mapping_sha256_mismatch")
    counts = Counter(targets.values())
    insist(counts == Counter({**EXPECTED_CODE_COUNTS, **EXPECTED_EXISTING_COUNTS}),
           "destination_counts_mismatch")
    source = {int(row["product_id"]): row for row in base.plan}
    approved_decisions = Counter(source[pid]["decision"] for pid in targets)
    protected_decisions = Counter(row["decision"] for pid, row in source.items()
                                  if pid not in targets)
    insist(approved_decisions == EXPECTED_SOURCE_DECISIONS,
           "historical_approved_mix_changed")
    insist(protected_decisions == EXPECTED_PROTECTED,
           "historical_protected_mix_changed")
    insist(all(targets[i] == "MAG_DRILL_PILOT_PINS"
               and source[i]["new_category_code"] == "CUT_ANNULAR"
               for i in range(7009, 7021)), "pilot_pin_overrides_missing")

    categories = ledger.get("new_categories")
    insist(isinstance(categories, list) and len(categories) == 17,
           "category_count_changed")
    insist(digest(categories) == EXPECTED_CATEGORIES_SHA256,
           "category_design_sha256_mismatch")
    expected_codes = set(EXPECTED_CODE_COUNTS)
    actual_codes = {row[0] for row in categories}
    insist(actual_codes == expected_codes and len(actual_codes) == 17,
           "missing_or_duplicate_new_category")
    by_cat = base.categories_by_id
    existing_slugs = {row["slug"].casefold() for row in base.categories}
    proposed_slugs: set[str] = set()
    proposals: list[dict[str, str]] = []
    for code, name, parent, slug in categories:
        insist(legacy.CODE_RE.fullmatch(code) is not None and
               bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)),
               "invalid_category_code_or_slug")
        insist(slug.casefold() not in existing_slugs
               and slug.casefold() not in proposed_slugs,
               "category_slug_collision")
        proposed_slugs.add(slug.casefold())
        parent_row = by_cat.get(str(parent))
        insist(parent_row is not None, "missing_parent_category")
        depth, seen, cursor = 2, {str(parent)}, parent_row
        while cursor["parent_id"]:
            parent_key = cursor["parent_id"]
            insist(parent_key not in seen and parent_key in by_cat,
                   "parent_cycle_or_missing_ancestor")
            seen.add(parent_key)
            depth += 1
            cursor = by_cat[parent_key]
        insist(depth <= 3, "category_depth_gt_3")
        insist(not any(c["category_name"] == name
                       and c["parent_id"] == str(parent) for c in base.categories),
               "category_parent_name_collision")
        proposals.append({
            "code": code, "name_fa": name, "parent_existing_id": str(parent),
            "parent_name": parent_row["category_name"], "depth": str(depth),
            "required_migration_count": str(counts[code]),
            "policy_count": "0", "status": "CORE",
            "reason": "owner approved exact product classification; review only",
            "create_authorized": "NO", "slug": slug,
        })

    rebased_plan: list[dict[str, str]] = []
    rebased_evidence: list[dict[str, str]] = []
    old_evidence = base.evidence_by_id
    for row in base.plan:
        pid = int(row["product_id"])
        updated = dict(row)
        if pid in targets:
            target = targets[pid]
            if target.startswith("existing:"):
                dest = target.split(":", 1)[1]
                insist(dest in by_cat and dest != row["source_category_id"],
                       "missing_or_same_existing_target")
                updated.update(decision="MOVE_EXISTING_REVIEW",
                               destination_existing_id=dest, new_category_code="")
            else:
                updated.update(decision="MOVE_NEW_REVIEW",
                               destination_existing_id="", new_category_code=target)
        elif row["decision"] in legacy.MOVE_STATUSES:
            # Explicitly protected: no silent movement from old candidate plan.
            updated.update(decision="HOLD", destination_existing_id="",
                           new_category_code="")
        rebased_plan.append(updated)
        ev = dict(old_evidence[str(pid)])
        for key in ("decision", "destination_existing_id", "new_category_code"):
            ev[key] = updated[key]
        rebased_evidence.append(ev)
    insist(Counter(row["decision"] for row in rebased_plan) == {
        "KEEP": 377, "KEEP_REVIEW": 2, "HOLD": 194, "HOLD_POLICY": 262,
        "MOVE_EXISTING_REVIEW": 58, "MOVE_NEW_REVIEW": 492,
    }, "final_decision_distribution")
    insist(sum(int(r["required_migration_count"]) for r in proposals) == 492,
           "new_category_population_count")
    rebased_evidence_by_id = legacy.rows_by(rebased_evidence, "product_id")
    return legacy.Audit(
        rebased_plan, rebased_evidence, proposals, base.products,
        base.categories, base.categories_by_id, rebased_evidence_by_id,
        base.products_by_id, legacy.sha(ledger_path),
        base.products_sha256, base.categories_sha256
    )
