#!/usr/bin/env python3
"""Read-only public evidence for Karzar homepage/carousel/category parity.

No credentials, writes, DB access or admin mutation. Run from authorized local
Codex environment if remote services are inaccessible from the cloud workspace.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SHOP = "https://www.karzartools.com"
API = "https://api.karzartools.com/api/v1"


def get_json(url: str, timeout: int) -> tuple[object | None, str | None]:
    request = Request(url, headers={"Accept": "application/json",
                                    "User-Agent": "Karzar-ReadOnly-Home-Parity/1.0"}, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None, f"HTTP {response.status}"
            return json.load(response), None
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def flatten_tree(tree: list[dict]) -> dict[int, dict]:
    by_id: dict[int, dict] = {}

    def walk(nodes: list[dict]) -> None:
        for node in nodes:
            if not isinstance(node, dict) or not isinstance(node.get("id"), int):
                continue
            by_id[node["id"]] = node
            walk(node.get("subcategories") or [])

    walk(tree)
    return by_id


def total_count(body: object) -> int | None:
    if not isinstance(body, dict):
        return None
    meta = body.get("meta")
    count = meta.get("total_count") if isinstance(meta, dict) else None
    return count if isinstance(count, int) and not isinstance(count, bool) else None


def product_count_query(base: str, timeout: int, **filters: object) -> dict:
    query = urlencode({"limit": 1, "skip": 0, **filters})
    body, error = get_json(f"{base.rstrip('/')}/products/?{query}", timeout)
    count = total_count(body)
    return {"count": count, "error": error or ("invalid_total_count" if count is None else None)}


def declared_image_candidates(product: dict) -> list[str]:
    """Non-placeholder URL presence only; *not* Next image allowlist verification."""
    import re

    fields = [product.get("thumbnail")]
    fields.extend(image.get("url") for image in (product.get("images") or [])
                  if isinstance(image, dict))
    blockers = (
        r"placeholder", r"woocommerce-placeholder", r"no[-_]?image",
        r"default[-_]?(?:image|product)", r"karzar-editorial\.svg",
        r"/images/placeholders/",
    )
    candidates: list[str] = []
    for value in fields:
        if not isinstance(value, str) or not value.strip():
            continue
        candidate = value.strip()
        if any(re.search(pattern, candidate, re.I) for pattern in blockers):
            continue
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


def sample_products(base: str, timeout: int, **filters: object) -> dict:
    """API GET product sample with image URL presence, not browser renderability."""
    query = urlencode({"limit": 12, "skip": 0, **filters})
    body, err = get_json(f"{base.rstrip('/')}/products/?{query}", timeout)
    if err:
        return {"error": err, "rows": [], "sample_size": None,
                "with_image_url_candidates": None}
    if not isinstance(body, dict) or not isinstance(body.get("data"), list):
        return {"error": "invalid_product_data", "rows": [], "sample_size": None,
                "with_image_url_candidates": None}
    rows = []
    for p in body["data"]:
        if not isinstance(p, dict):
            return {"error": "invalid_product_row", "rows": [], "sample_size": None,
                    "with_image_url_candidates": None}
        candidates = declared_image_candidates(p)
        rows.append({"id": p.get("id"), "sku": p.get("sku"),
                     "has_declared_image_url": bool(candidates),
                     "image_url_candidates": len(candidates)})
    return {
        "error": None,
        "sample_size": len(rows),
        "with_image_url_candidates": sum(row["has_declared_image_url"] for row in rows),
        "renderable_card_count": None,  # requires Storefront runtime allowlist + browser
        "rows": rows,
    }


# Mirrors Storefront resolveCarouselCategory's legacy ID-zero matching for the
# two seeded homepage rails; unlike the former probe, a missing public slug
# does NOT imply the browser cannot resolve a unique live Persian category name.
# Positive published IDs always win, even when their marketing title differs.
LEGACY_HOME_CATEGORY_NAMES = {
    "andaze-giri": (
        "اندازه‌گیری",
        ("اندازه‌گیری", "اندازه گیری", "ابزار اندازه‌گیری",
         "اندازه گیری دقیق", "اندازه‌گیری دقیق",
         "اندازه گیری آزمایشگاهی", "اندازه گیری فرز CNC"),
    ),
    "dastgah-sanati": (
        "دستگاه‌های صنعتی",
        ("دستگاه‌های صنعتی", "دستگاه های صنعتی"),
    ),
}


def normalized_category_label(value: object) -> str:
    return str(value or "").strip().replace("\u200c", "").replace("ي", "ی").replace("ك", "ک").lower()


def resolve_exact_category(section: dict, by_id: dict[int, dict]) -> dict:
    category_id = section.get("categoryId", 0)
    if isinstance(category_id, int) and not isinstance(category_id, bool) and category_id > 0:
        node = by_id.get(category_id)
        return {"category_id": category_id, "status": "exact_id" if node else "STALE_ID",
                "category_name": node.get("name") if node else None}

    slug = normalized_category_label(section.get("categorySlug"))
    hits = [node for node in by_id.values()
            if normalized_category_label(node.get("slug")) == slug] if slug else []
    if len(hits) == 1:
        return {"category_id": hits[0]["id"], "status": "exact_slug",
                "category_name": hits[0].get("name")}
    if len(hits) > 1:
        return {"category_id": None, "status": "AMBIGUOUS_SLUG", "category_name": None}

    legacy = LEGACY_HOME_CATEGORY_NAMES.get(slug)
    if legacy:
        canonical_name, aliases = legacy
        name_hits = [node for node in by_id.values()
                     if normalized_category_label(node.get("name")) ==
                     normalized_category_label(canonical_name)]
        if len(name_hits) == 1:
            return {"category_id": name_hits[0]["id"], "status": "exact_legacy_name",
                    "category_name": name_hits[0].get("name")}
        if len(name_hits) > 1:
            return {"category_id": None, "status": "AMBIGUOUS_NAME",
                    "category_name": None}
        allowed = {normalized_category_label(alias) for alias in aliases}
        alias_hits = [node for node in by_id.values()
                      if normalized_category_label(node.get("name")) in allowed]
        if len(alias_hits) == 1:
            return {"category_id": alias_hits[0]["id"], "status": "exact_legacy_alias",
                    "category_name": alias_hits[0].get("name")}
        if len(alias_hits) > 1:
            return {"category_id": None, "status": "AMBIGUOUS_ALIAS",
                    "category_name": None}

    return {"category_id": None, "status": "NO_EXACT_CATEGORY",
            "category_name": None}

def run(shop: str, api: str, timeout: int) -> dict:
    layout, layout_err = get_json(f"{shop.rstrip('/')}/api/storefront/home-layout", timeout)
    categories, categories_err = get_json(f"{api.rstrip('/')}/categories/tree", timeout)
    if isinstance(categories, dict):
        categories = categories.get("data")
    if not isinstance(categories, list) and not categories_err:
        categories_err = "invalid_categories_tree"
    if not isinstance(layout, dict) and not layout_err:
        layout_err = "invalid_home_layout"
    by_id = flatten_tree(categories) if isinstance(categories, list) else {}
    result: dict = {
        "mode": "READ_ONLY_PUBLIC_GET",
        "errors": {"home_layout": layout_err, "categories_tree": categories_err},
        "layout": {"publishedAt": None, "section_ids": [], "categories_section_count": 0},
        "discounts": {},
        "carousels": [],
        "navigation": {},
    }

    sections = layout.get("sections", []) if isinstance(layout, dict) else []
    if not isinstance(sections, list):
        sections = []
    result["layout"] = {
        "publishedAt": layout.get("publishedAt") if isinstance(layout, dict) else None,
        "section_ids": [s.get("id") for s in sections if isinstance(s, dict)],
        "categories_section_count": sum(1 for s in sections
                                        if isinstance(s, dict) and s.get("type") == "categories"),
        "source_note": "Old v1 packs predate a managed categories section; PR607 normalizes it in memory",
    }
    result["discounts"] = {
        "active_priced_sale": product_count_query(api, timeout, on_sale="true"),
        "active_available_sale": product_count_query(api, timeout, on_sale="true",
                                                     in_stock="true", sort="discount_desc"),
        "sample": sample_products(api, timeout, on_sale="true", in_stock="true",
                                  sort="discount_desc"),
        "section_enabled": next((item.get("enabled") is not False for item in sections
                                 if isinstance(item, dict) and item.get("type") == "discounts"), None),
        "rule": "original_price > base_price AND active AND available",
        "image_note": "Declared URL candidates are NOT validated against Storefront Next image allowlist",
    }
    for section in sections:
        if not isinstance(section, dict) or section.get("type") != "category_carousel":
            continue
        resolved = resolve_exact_category(section, by_id)
        count = (
            product_count_query(api, timeout, category_id=resolved["category_id"], in_stock="true")
            if resolved["category_id"] else {"count": None, "error": "unresolved_category"}
        )
        result["carousels"].append({
            "id": section.get("id"), "title": section.get("title"),
            "enabled": section.get("enabled"), **resolved,
            "available_active_products": count,
            "image_sample": (
                sample_products(api, timeout, category_id=resolved["category_id"],
                                in_stock="true")
                if resolved["category_id"] else {"error": "unresolved_category"}
            ),
            "live_subtree_product_count": (by_id.get(resolved["category_id"]) or {}).get("product_count"),
        })

    plan_path = (Path(__file__).resolve().parents[1] /
                 "frontend/Storefront/src/config/phase1-buyer-navigation.json")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        planned = [node for node in plan["groups_and_links"]
                   if node.get("kind") == "EXISTING_CATEGORY_LINK" and
                   isinstance(node.get("source_category_id"), int)]
        missing = [node["source_category_id"] for node in planned
                   if node["source_category_id"] not in by_id]
        renamed = [{"id": node["source_category_id"],
                    "plan_name": node.get("display_name"),
                    "live_name": by_id[node["source_category_id"]].get("name")}
                   for node in planned
                   if node["source_category_id"] in by_id and
                   node.get("display_name") != by_id[node["source_category_id"]].get("name")]
        result["navigation"] = {
            "planned_links": len(planned), "live_tree_nodes": len(by_id),
            "missing_planned_ids": sorted(set(missing)),
            "live_names_differ_from_frozen_plan": renamed,
            "hidden_live_categories": sorted(n["id"] for n in by_id.values()
                                             if n.get("megamenu_hidden") is True),
            "as_leaf_live_categories": sorted(n["id"] for n in by_id.values()
                                              if n.get("megamenu_as_leaf") is True),
        }
        if categories_err:
            result["navigation"] = {"error": categories_err, "planned_links": len(planned)}
    except (OSError, ValueError, KeyError) as exc:
        result["navigation"] = {"error": str(exc)}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shop", default=SHOP)
    parser.add_argument("--api", default=API)
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--out", type=Path, help="Optional local JSON evidence path")
    args = parser.parse_args()
    if args.timeout < 1 or args.timeout > 120:
        parser.error("--timeout must be 1..120")
    report = run(args.shop, args.api, args.timeout)
    data = json.dumps(report, ensure_ascii=False, indent=2)
    print(data)
    if args.out:
        args.out.write_text(data + "\n", encoding="utf-8")
    failed = any(report["errors"].values())
    failed |= any(v.get("error") for v in report["discounts"].values() if isinstance(v, dict))
    failed |= any(c["available_active_products"].get("error") for c in report["carousels"]
                  if c["enabled"] is not False)
    failed |= bool(report["navigation"].get("error"))
    failed |= any(c.get("image_sample", {}).get("error") for c in report["carousels"]
                  if c["enabled"] is not False)
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
