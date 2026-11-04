#!/usr/bin/env python3
"""Read-only live taxonomy recount and protected category-156 oil cohort pilot.

All database reads delegate to the guarded Phase 1B baseline exporter.
No remote file writes, updates, migrations, category APPLY or SEO changes.
Run from an operator workstation with SSH access; never from CI.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

DOSSIER = (
    ROOT / "audit/taxonomy-phase1b-route-b2-architecture-review-2026-10-18"
    / "E-SENSITIVE-CATEGORY-DOSSIER.csv"
)
FROZEN_CATEGORY = 156
FROZEN_COUNT = 27
PROPOSED_CODE = "KZ.CAT.FLUIDS_INDUSTRIAL_OIL"
HISTORICAL_DIRECT_COUNTS = {116: 571, 117: 40, 118: 0, 156: 27, 164: 80, 55: 29}
FIELDNAMES = (
    "product_id", "historical_category_id", "current_category_id",
    "current_category_name", "sku", "manufacturer_code", "product_name",
    "brand", "product_type_id", "product_type_code", "product_type_name",
    "is_active", "is_available", "base_price", "sellable",
    "census_status", "review_status", "proposed_target_code",
    "target_approved", "product_mapping_apply_authorized",
)


def protected_ids_from_dossier(text: str) -> tuple[int, ...]:
    """Fail closed on historical cohort corruption or scope changes."""
    rows = [r for r in csv.DictReader(io.StringIO(text)) if r.get("category_id") == "156"]
    if len(rows) != 1:
        raise ValueError(f"expected exactly one category-156 dossier row, got={len(rows)}")
    row = rows[0]
    if row.get("protected_cohort") != "YES_PROTECTED_27":
        raise ValueError("protected_cohort designation changed")
    if row.get("published_code") != PROPOSED_CODE:
        raise ValueError("proposed stable category code changed")
    tokens = (row.get("product_ids") or "").split("|")
    if not all(x.isdecimal() and int(x) > 0 for x in tokens):
        raise ValueError("invalid protected product IDs")
    ids = tuple(int(x) for x in tokens)
    if len(ids) != FROZEN_COUNT or len(set(ids)) != FROZEN_COUNT:
        raise ValueError(f"frozen cohort mismatch: count={len(ids)} distinct={len(set(ids))}")
    return ids


def _as_bool(value: str) -> bool:
    return str(value).strip().lower() in {"true", "t", "1", "yes"}


def _sku_status(product: dict[str, str] | None) -> str:
    if product is None:
        return "NOT_IN_NONDELETED_CENSUS"
    try:
        category_id = int(product.get("category_id") or "0")
    except ValueError:
        return "REVIEW_INVALID_CATEGORY_ID"
    return "IN_FROZEN_CATEGORY_156" if category_id == FROZEN_CATEGORY else "MOVED_FROM_156_REVIEW"


def _enrich(product_id: int, product: dict[str, str] | None, *,
            historical_category_id: str, is_new: bool) -> dict[str, str]:
    p = product or {}
    sellable = bool(product) and _as_bool(p.get("is_active", "")) and (
        _as_bool(p.get("is_available", "")) and bool((p.get("base_price") or "").strip())
    )
    status = "NEW_IN_CATEGORY_156_SINCE_FROZEN_CENSUS" if is_new else _sku_status(product)
    return {
        "product_id": str(product_id),
        "historical_category_id": historical_category_id,
        "current_category_id": str(p.get("category_id") or ""),
        "current_category_name": str(p.get("category_name") or ""),
        "sku": str(p.get("sku") or ""),
        "manufacturer_code": str(p.get("manufacturer_code") or ""),
        "product_name": str(p.get("product_name") or ""),
        "brand": str(p.get("brand") or ""),
        "product_type_id": str(p.get("product_type_id") or ""),
        "product_type_code": str(p.get("product_type_code") or ""),
        "product_type_name": str(p.get("product_type_name") or ""),
        "is_active": str(p.get("is_active") or ""),
        "is_available": str(p.get("is_available") or ""),
        "base_price": str(p.get("base_price") or ""),
        "sellable": str(bool(sellable)),
        "census_status": status,
        "review_status": "PRODUCT_LEVEL_EVIDENCE_REQUIRED",
        "proposed_target_code": PROPOSED_CODE,
        "target_approved": "NO",
        "product_mapping_apply_authorized": "NO",
    }


def reconcile(
    frozen_ids: tuple[int, ...], products: list[dict[str, str]],
    categories: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict]:
    """Pure deterministic analysis. Never infers technical product identity."""
    if len(frozen_ids) != FROZEN_COUNT or len(set(frozen_ids)) != FROZEN_COUNT:
        raise ValueError("invalid frozen cohort")
    indexed: dict[int, dict[str, str]] = {}
    for row in products:
        raw = str(row.get("product_id") or "").strip()
        if not raw.isdecimal() or int(raw) <= 0 or int(raw) in indexed:
            raise ValueError(f"invalid or duplicate live product ID: {raw!r}")
        indexed[int(raw)] = row
    category_ids = [str(c.get("id") or "") for c in categories]
    if any(not x.isdecimal() for x in category_ids) or len(category_ids) != len(set(category_ids)):
        raise ValueError("missing or duplicate category ID in census")
    frozen_set = set(frozen_ids)
    pilot_rows = [
        _enrich(pid, indexed.get(pid), historical_category_id="156", is_new=False)
        for pid in frozen_ids
    ]
    additional_rows = [
        _enrich(pid, p, historical_category_id="", is_new=True)
        for pid, p in sorted(indexed.items())
        if str(p.get("category_id") or "") == "156" and pid not in frozen_set
    ]
    category_counts = Counter(str(p.get("category_id") or "") for p in products)
    cohort_counts = {
        str(cid): {
            "historical_direct_non_deleted": old,
            "current_direct_non_deleted": category_counts.get(str(cid), 0),
            "delta": category_counts.get(str(cid), 0) - old,
        }
        for cid, old in HISTORICAL_DIRECT_COUNTS.items()
    }
    states = Counter(row["census_status"] for row in pilot_rows)
    summary = {
        "historical_reference_date": "2026-10-15",
        "historical_non_deleted_product_count": 6536,
        "live_non_deleted_product_count": len(products),
        "historical_category_count": 135,
        "current_category_count": len(categories),
        "protected_expected": FROZEN_COUNT,
        "protected_present_in_non_deleted_census": FROZEN_COUNT - states["NOT_IN_NONDELETED_CENSUS"],
        "protected_remain_in_156": states["IN_FROZEN_CATEGORY_156"],
        "protected_moved_from_156": states["MOVED_FROM_156_REVIEW"],
        "protected_invalid_category_id": states["REVIEW_INVALID_CATEGORY_ID"],
        "protected_missing_from_non_deleted_census": states["NOT_IN_NONDELETED_CENSUS"],
        "additional_non_deleted_products_in_156": len(additional_rows),
        "selected_category_recount": cohort_counts,
        "protected_cohort_review_required": True,
        "all_product_mapping_approved": False,
        "category_apply_authorized": False,
        "production_mutation": "NO",
        "caveat": (
            "Categories and products are exported in separate read-only transactions, "
            "not one atomic snapshot. Missing non-deleted IDs may be deleted, moved outside "
            "the export scope or absent; this report cannot determine the reason."
        ),
    }
    return pilot_rows, additional_rows, summary


def _csv_text(rows: list[dict[str, str]]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDNAMES, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def _write_outputs(out_dir: Path, results: dict[str, str]) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise RuntimeError(f"refuse overwrite of non-empty output directory: {out_dir}")
    if out_dir == ROOT or ROOT in out_dir.parents:
        raise RuntimeError("refuse output inside repository (live product evidence must stay local)")
    out_dir.mkdir(parents=True, exist_ok=True)
    sha_lines = []
    for filename, body in results.items():
        data = body.encode("utf-8")
        (out_dir / filename).write_bytes(data)
        sha_lines.append(f"{hashlib.sha256(data).hexdigest()}  {filename}")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh-host", default="karzar-vps")
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    out_dir = args.out_dir.expanduser().resolve()
    if not DOSSIER.is_file():
        raise RuntimeError(f"missing immutable B2 dossier: {DOSSIER}")
    dossier_bytes = DOSSIER.read_bytes()
    frozen_ids = protected_ids_from_dossier(dossier_bytes.decode("utf-8-sig"))
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()

    # Import only on live audit execution; unit tests never connect to databases.
    from audit_taxonomy_phase1b_baseline import (  # noqa: PLC0415
        collect_identity, export_categories_tsv, export_products_csv,
        parse_categories_tsv,
    )

    # FAIL CLOSED: identity includes exact VPS hostname, DB, user, PostgreSQL
    # system_identifier, and explicit transaction_read_only verification.
    identity = collect_identity(args.ssh_host, git_sha)
    categories = parse_categories_tsv(export_categories_tsv(args.ssh_host))
    with tempfile.TemporaryDirectory(prefix="karzar_oils_156_readonly_") as tmp:
        csv_path = Path(tmp) / "live_non_deleted_products.csv"
        export_products_csv(csv_path, args.ssh_host)
        with csv_path.open(encoding="utf-8", newline="") as handle:
            products = list(csv.DictReader(handle))

    pilot, additions, summary = reconcile(frozen_ids, products, categories)
    summary.update({
        "status": "LIVE_READONLY_RECONCILIATION_COMPLETED_NOT_APPLIED",
        "collected_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dossier_sha256": hashlib.sha256(dossier_bytes).hexdigest(),
        "repository_git_sha": git_sha,
        "production_identity": identity,
        "historical_cohort_exact_ids": list(frozen_ids),
        "approval_scope": "READ_ONLY_EVIDENCE_ONLY",
        "next_step": "Human review of product identity, manufacturer, price/stock and destination category; no APPLY",
    })
    _write_outputs(out_dir, {
        "00-IDENTITY-AND-RECOUNT.json": json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        "01-27-PROTECTED-OILS-REVIEW.csv": _csv_text(pilot),
        "02-NEW-IN-156-REVIEW.csv": _csv_text(additions),
    })
    print(json.dumps({
        "status": summary["status"], "output": str(out_dir),
        "protected": summary["protected_expected"],
        "present": summary["protected_present_in_non_deleted_census"],
        "moved": summary["protected_moved_from_156"],
        "missing": summary["protected_missing_from_non_deleted_census"],
        "new_in_156": summary["additional_non_deleted_products_in_156"],
        "production_mutation": "NO",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
