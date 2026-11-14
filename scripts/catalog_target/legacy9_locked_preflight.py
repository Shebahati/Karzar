#!/usr/bin/env python3
"""Fail-closed local READ-ONLY preflight for legacy-9 category migration planning.

This tool reads CSVs only. No DB connections, SQL, SSH, and no APPLY flag.
Examples:
python scripts/catalog_target/legacy9_locked_preflight.py \
  --plan audit/taxonomy-legacy9-20261114/locked_sku_decisions_1385.csv \
  --proposals audit/taxonomy-legacy9-20261114/category_proposals_v2.csv \
  --products "$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324/02_LEGACY_9_PRODUCTS.csv" \
  --categories "$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324/01_ALL_CATEGORIES.csv"
"""
import argparse
import collections
import csv
import hashlib
import json
import sys
from pathlib import Path

SOURCES = {47: 41, 55: 165, 116: 571, 117: 40, 125: 199, 156: 27, 158: 196, 160: 66, 164: 80}
STATUSES = {
    "KEEP": 377,
    "KEEP_REVIEW": 2,
    "MOVE_EXISTING_REVIEW": 20,
    "MOVE_NEW_REVIEW": 357,
    "HOLD": 367,
    "HOLD_POLICY": 262,
}
MOVE = {"MOVE_EXISTING_REVIEW", "MOVE_NEW_REVIEW"}


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise AssertionError(f"empty file: {path}")
    return rows


def check(plan_file, proposals_file, product_file, category_file):
    plan = read_csv(plan_file)
    proposals = read_csv(proposals_file)
    products = read_csv(product_file)
    categories = read_csv(category_file)
    errors = []
    def fail(message):
        errors.append(message)
    if len(plan) != 1385:
        fail(f"locked plan row count {len(plan)} != 1385")
    p_ids = [p["product_id"] for p in plan]
    if len(set(p_ids)) != len(p_ids):
        fail("duplicate product ID in plan")
    sources = collections.Counter(int(p["source_category_id"]) for p in plan)
    if dict(sources) != SOURCES:
        fail(f"locked source cohort drift: {dict(sources)}")
    decisions = collections.Counter(p["decision"] for p in plan)
    if dict(decisions) != STATUSES:
        fail(f"locked decisions drift: {dict(decisions)}")
    prop_ids = [p["code"] for p in proposals]
    if len(prop_ids) != len(set(prop_ids)):
        fail("duplicate new category code")
    proposed = set(prop_ids)
    cat_rows = {c["category_id"]: c for c in categories}
    if len(cat_rows) != len(categories):
        fail("duplicate category IDs")
    live = {p["product_id"]: p for p in products}
    if len(live) != len(products):
        fail("duplicate live product ID")
    if set(live) != set(p_ids):
        missing = sorted(set(p_ids) - set(live))
        extra = sorted(set(live) - set(p_ids))
        fail(f"cohort drift: missing={missing[:15]} extra={extra[:15]} (counts {len(missing)}/{len(extra)})")
    changed = []
    for p in plan:
        pid = p["product_id"]
        row = live.get(pid)
        if row is None:
            continue
        if row["sku"] != p["sku"]:
            changed.append(f"{pid}: SKU")
        if row["current_category_id"] != p["source_category_id"]:
            changed.append(f"{pid}: category")
        if hashlib.sha256(row["product_name"].encode("utf-8")).hexdigest() != p["name_sha256"]:
            changed.append(f"{pid}: title sha256")
        if row["is_active"].lower() not in {"t", "true", "1"} or row["is_deleted"].lower() not in {"f", "false", "0"}:
            changed.append(f"{pid}: active/deleted")
        if p["source_category_id"] not in cat_rows:
            changed.append(f"{pid}: source category missing")
        status = p["decision"]
        ex = p["destination_existing_id"]
        proposed_code = p["new_category_code"]
        if status == "MOVE_EXISTING_REVIEW":
            if not ex or ex not in cat_rows or ex == p["source_category_id"] or proposed_code:
                changed.append(f"{pid}: invalid existing target")
        elif status == "MOVE_NEW_REVIEW":
            if ex or proposed_code not in proposed:
                changed.append(f"{pid}: invalid proposed target")
        elif status not in MOVE:
            if ex:
                changed.append(f"{pid}: HOLD/KEEP has an existing target")
            if proposed_code and status != "HOLD_POLICY":
                changed.append(f"{pid}: invalid proposed target outside policy HOLD")
    if changed:
        fail("row identity/target drift: " + " | ".join(changed[:25]) + f" (total={len(changed)})")
    if set(SOURCES) - {int(k) for k in cat_rows}:
        fail("source category missing from live categories")
    for p in proposals:
        parent = cat_rows.get(p["parent_existing_id"])
        if parent is None:
            fail(f"unknown parent for {p['code']}")
            continue
        # Parent depth from actual tree; max commerce depth 3.
        depth = 1
        seen = {p["parent_existing_id"]}
        node = parent
        while node["parent_id"]:
            ident = node["parent_id"]
            if ident in seen or ident not in cat_rows:
                fail(f"category tree cycle or missing ancestor: {p['code']}")
                break
            seen.add(ident)
            depth += 1
            node = cat_rows[ident]
        if depth + 1 > 3:
            fail(f"illegal category depth for {p['code']}: {depth + 1}")
        if p["create_authorized"] != "NO":
            fail(f"unexpected automatic creation authorization for {p['code']}")
    counted = collections.Counter(p["new_category_code"] for p in plan if p["decision"] == "MOVE_NEW_REVIEW")
    for p in proposals:
        if counted.get(p["code"], 0) != int(p["required_migration_count"]):
            fail(f"new category population mismatch: {p['code']}")
    summary = {
        "mode": "READ_ONLY_CSV_PREFLIGHT",
        "result": "PASS" if not errors else "BLOCKED",
        "locked_skus": len(plan),
        "source_categories": dict(sorted(sources.items())),
        "decisions": dict(decisions),
        "new_leaf_proposals": len(proposals),
        "move_to_existing": decisions["MOVE_EXISTING_REVIEW"],
        "move_to_new": decisions["MOVE_NEW_REVIEW"],
        "unresolved": decisions["HOLD"] + decisions["HOLD_POLICY"],
        "errors": errors[:30],
        "allow_production_apply": False,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


def main():
    parser = argparse.ArgumentParser(description="READ-ONLY CSV guard for all 1385 legacy category SKUs")
    for arg in ("plan", "proposals", "products", "categories"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    args = parser.parse_args()
    try:
        return check(args.plan, args.proposals, args.products, args.categories)
    except (AssertionError, ValueError, KeyError, OSError) as exc:
        print(f"LEGACY9_PREFLIGHT_BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
