#!/usr/bin/env python3
"""READ-ONLY Canon D1 migration preflight: current buyer plan vs public L1 nav groups.

No auth, POST/PUT, production mutations, or automatic migration. Exit non-zero
if the API is unavailable, but never mislabel a failure as an empty publication.

Example (from repository root):
    python3 scripts/issue610_nav_parity_readonly.py \
      --out /tmp/karzar-issue610-parity-readonly.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO = Path(__file__).resolve().parents[1]
DEFAULT_API = "https://api.karzartools.com/api/v1"


def read_json(url: str, timeout: int) -> object:
    request = Request(url, method="GET", headers={
        "Accept": "application/json", "User-Agent": "Karzar-Issue610-ReadOnly/1.0"})
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"GET {url}: HTTP {response.status}")
        return json.load(response)


def flatten(nodes: list[dict]) -> dict[int, dict]:
    result: dict[int, dict] = {}
    def walk(branch: list[dict]) -> None:
        for node in branch:
            if not isinstance(node, dict) or not isinstance(node.get("id"), int):
                raise ValueError("Unrecognized live category-tree node")
            if node["id"] in result:
                raise ValueError(f"Duplicate live category ID {node['id']}")
            result[node["id"]] = node
            walk(node.get("subcategories") or [])
    walk(nodes)
    return result


def commerce_root(category_id: int, live: dict[int, dict]) -> int | None:
    seen: set[int] = set()
    current = category_id
    while current in live and current not in seen:
        seen.add(current)
        parent = live[current].get("parent_id")
        if parent is None:
            return current
        if not isinstance(parent, int):
            break
        current = parent
    return None


def planned_group_lookup(plan: dict) -> dict[int, str]:
    nodes = {node["navigation_key"]: node for node in plan["groups_and_links"]}
    groups = set(plan["buyer_group_order"])
    result: dict[int, str] = {}
    for node in nodes.values():
        category_id = node.get("source_category_id")
        if node.get("kind") != "EXISTING_CATEGORY_LINK" or not isinstance(category_id, int):
            continue
        key = node.get("parent_navigation_key") or ""
        seen: set[str] = set()
        while key not in groups and key not in seen:
            seen.add(key)
            key = nodes.get(key, {}).get("parent_navigation_key") or ""
        if key in groups:
            if category_id in result and result[category_id] != key:
                raise ValueError(f"Planned category {category_id} belongs to two buyer groups")
            result[category_id] = key
    return result


def published_root_owners(rows: list[dict], live: dict[int, dict]) -> tuple[dict[int, str], dict]:
    owners: dict[int, str] = {}
    stale: list[dict] = []
    duplicated: list[dict] = []
    non_l1: list[dict] = []
    for row in rows:
        for cid in row.get("root_category_ids") or []:
            if cid not in live:
                stale.append({"id": cid, "group": row.get("slug")})
                continue
            if live[cid].get("parent_id") is not None:
                non_l1.append({"id": cid, "group": row.get("slug")})
                continue
            if cid in owners:
                duplicated.append({"id": cid, "first": owners[cid], "second": row.get("slug")})
                continue
            owners[cid] = row["slug"]
    return owners, {"missing_l1_ids": stale, "invalid_child_ids": non_l1,
                    "duplicate_root_assignments": duplicated}


def load_legacy_supplements(path: Path) -> dict[int, str]:
    """Read hardcoded retained IDs as evidence, not as new normative mappings."""
    text = path.read_text(encoding="utf-8")
    pattern = r"RETAINED_LEGACY_GROUP_BY_ID[^=]*=\s*\{(.*?)\}"
    m = re.search(pattern, text, flags=re.S)
    if not m:
        raise ValueError("Cannot find retained legacy buyer mapping for the preflight")
    return {int(cid): group for cid, group in re.findall(
        r"(\d+):\s*\"(KZ\.CAT\.BUYER_[A-Z_]+)\"", m.group(1))}


def load_pr598_supplements(path: Path, live: dict[int, dict]) -> tuple[dict[int, str], list[dict]]:
    """Match PR598's 19 approved leaves by exact live slug/name/parent, not guessed IDs."""
    source = path.read_text(encoding="utf-8")
    matcher = re.compile(
        r'\{\s*code:\s*"([^"]+)",\s*buyerGroupKey:\s*"([^"]+)",'
        r'\s*parentCategoryId:\s*(\d+),\s*categoryName:\s*"([^"]+)",'
        r'\s*canonicalSlug:\s*"([^"]+)"\s*\}')
    specs = matcher.findall(source)
    if len(specs) != 19:
        raise ValueError(f"PR598 expected 19 specifications; parsed {len(specs)}")
    mapping: dict[int, str] = {}
    missing: list[dict] = []
    for code, group, raw_parent, name, slug in specs:
        candidates = [
            node for node in live.values()
            if node.get("name") == name and node.get("slug") == slug
            and node.get("parent_id") == int(raw_parent)
        ]
        if len(candidates) != 1:
            missing.append({"code": code, "slug": slug,
                            "parent_id": int(raw_parent), "matches": len(candidates)})
        else:
            mapping[candidates[0]["id"]] = group
    return mapping, missing


def _normalized_group_label(value: str) -> str:
    """Exact Persian display-label comparison; never fuzzy-match group identity."""
    return re.sub(
        r"\s+", " ", value.strip().replace("\u200c", "")
        .replace("ي", "ی").replace("ك", "ک")
    ).lower()


def match_old_group_identities(plan: dict, published: list[dict]) -> tuple[dict[str, str], list[dict]]:
    """Only uniquely matching *display labels* can prove equivalent group IDs.

    Frozen KZ.CAT.BUYER_* keys and persisted API slugs are different ID
    namespaces. Never report 109 false category moves by direct string compare.
    A renamed/new group remains UNMAPPED until owner approves the crosswalk.
    """
    roots = set(plan["buyer_group_order"])
    labels: dict[str, str] = {
        node["navigation_key"]: node["display_name"]
        for node in plan["groups_and_links"]
        if node.get("navigation_key") in roots
        and node.get("kind") == "GROUP"
        and isinstance(node.get("display_name"), str)
    }
    by_label: dict[str, list[str]] = {}
    for row in published:
        name = row.get("label")
        slug = row.get("slug")
        if not isinstance(name, str) or not isinstance(slug, str):
            continue
        by_label.setdefault(_normalized_group_label(name), []).append(slug)

    proposed = {
        key: by_label[_normalized_group_label(label)][0]
        for key, label in labels.items()
        if len(by_label.get(_normalized_group_label(label), [])) == 1
    }
    seen = set()
    duplicates = set()
    for mapped in proposed.values():
        if mapped in seen:
            duplicates.add(mapped)
        seen.add(mapped)
    confirmed = {key: slug for key, slug in proposed.items() if slug not in duplicates}
    unresolved = [
        {"old_group_key": key, "old_group_label": labels.get(key),
         "reason": "NO_UNIQUE_LABEL_MATCH_OR_RELABELED"}
        for key in plan["buyer_group_order"] if key not in confirmed
    ]
    return confirmed, unresolved


def compare(plan: dict, live: dict[int, dict], groups: list[dict],
            configured: bool | None, retained: dict[int, str],
            disabled_root_ids: list[int] | None = None) -> dict:
    old = planned_group_lookup(plan)
    for cid, group in retained.items():
        old.setdefault(cid, group)
    new_owners, invalid = published_root_owners(groups, live)
    disabled = set(disabled_root_ids or [])
    identities, unresolved = match_old_group_identities(plan, groups)
    new_labels = {row["slug"]: row.get("label") for row in groups}
    differences: list[dict] = []
    for cid in sorted(set(old) | set(live)):
        if cid not in live:
            if cid in old:
                differences.append({"id": cid, "kind": "OLD_LINK_MISSING_IN_LIVE_TREE",
                                    "old_group": old[cid]})
            continue
        node = live[cid]
        root = commerce_root(cid, live)
        target = new_owners.get(root)
        if configured is True and groups and target is None and root not in disabled:
            target = f"root-{root}" if root is not None else None
        earlier = old.get(cid)
        if earlier is None and target is None:
            continue
        expected = identities.get(earlier) if earlier is not None else None
        # None means UNKNOWN identity, not "no move"; only a confirmed crosswalk
        # can support a true/false movement claim.
        moved = (expected != target) if configured is True and expected else None
        differences.append({
            "id": cid, "name": node.get("name"), "slug": node.get("slug"),
            "root_id": root, "product_count": node.get("product_count"),
            "hidden": bool(node.get("megamenu_hidden")),
            "old_group": earlier,
            "expected_new_group_if_identifiable": expected,
            "new_published_group": target,
            "new_group_label": new_labels.get(target),
            "disabled_root": root in disabled,
            "group_changed": moved,
        })
    return {
        "configured": configured,
        "source_note": (
            "configured=null means older public API; group_changed=null means "
            "old and published group identities could not be matched exactly by label"
        ),
        "confirmed_group_identity_crosswalk": identities,
        "unresolved_old_group_identities": unresolved,
        "old_planned_link_count": sum(1 for n in plan["groups_and_links"]
                                       if n.get("kind") == "EXISTING_CATEGORY_LINK"),
        "old_unique_planned_category_count": len(old),
        "live_node_count": len(live),
        "public_enabled_nav_group_count": len(groups),
        "live_root_count": sum(1 for n in live.values() if n.get("parent_id") is None),
        "invalid_public_mappings": invalid,
        "missing_old_ids": sorted(cid for cid in old if cid not in live),
        "unassigned_public_root_ids": sorted(
            cid for cid, node in live.items()
            if node.get("parent_id") is None and cid not in new_owners),
        "diff_rows": differences,
        "group_changes": sum(1 for row in differences if row.get("group_changed") is True),
        "unresolved_link_identity_count": sum(
            1 for row in differences
            if row.get("old_group") is not None and row.get("group_changed") is None
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.timeout < 1 or args.timeout > 120:
        parser.error("timeout must be 1..120")
    api = args.api.rstrip("/")
    try:
        raw_tree = read_json(f"{api}/categories/tree", args.timeout)
        if isinstance(raw_tree, dict):
            raw_tree = raw_tree.get("data")
        if not isinstance(raw_tree, list):
            raise ValueError("Unexpected GET /categories/tree schema")
        live = flatten(raw_tree)
        nav = read_json(f"{api}/nav-groups/", args.timeout)
        if not isinstance(nav, dict) or not isinstance(nav.get("data"), list):
            raise ValueError("Unexpected GET /nav-groups/ schema")
        configured = nav.get("configured")
        if not isinstance(configured, bool):
            configured = None
        disabled_roots = nav.get("disabled_root_category_ids")
        if not isinstance(disabled_roots, list):
            disabled_roots = []
        elif any(not isinstance(cid, int) or cid < 1 for cid in disabled_roots):
            raise ValueError("Invalid disabled_root_category_ids public API field")
        plan = json.loads((REPO / "frontend/Storefront/src/config/phase1-buyer-navigation.json")
                          .read_text(encoding="utf-8"))
        buyer_source = REPO / "frontend/Storefront/src/config/buyer-navigation.ts"
        retained = load_legacy_supplements(buyer_source)
        pr598, missing_pr598 = load_pr598_supplements(buyer_source, live)
        extra_collisions = [cid for cid, group in pr598.items()
                            if cid in retained and retained[cid] != group]
        if extra_collisions:
            raise ValueError(f"Conflicting retained-vs-PR598 placement: {extra_collisions}")
        report = {
            "mode": "READ_ONLY_PUBLIC_GET_NO_APPLY",
            "api": api,
            "pr598_new_leaf_matches": len(pr598),
            "pr598_new_leaf_missing": missing_pr598,
            "evidence": compare(plan, live, nav["data"], configured,
                                {**retained, **pr598}, disabled_roots),
        }
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError,
            RuntimeError, json.JSONDecodeError) as exc:
        report = {"mode": "READ_ONLY_PUBLIC_GET_NO_APPLY", "status": "ERROR",
                  "error": f"{type(exc).__name__}: {exc}"}
    output = json.dumps(report, ensure_ascii=False, indent=2)
    print(output)
    if args.out:
        args.out.write_text(output + "\n", encoding="utf-8")
    return 2 if report.get("status") == "ERROR" else 0


if __name__ == "__main__":
    sys.exit(main())
