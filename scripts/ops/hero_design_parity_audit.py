#!/usr/bin/env python3
"""Read-only parity audit: Storefront static hero-design.json vs API published pack."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_PATH = REPO_ROOT / "frontend" / "Storefront" / "public" / "hero-design.json"
def default_api_url() -> str:
    base = (
        __import__("os").environ.get("KARZAR_API_BASE")
        or __import__("os").environ.get("NEXT_PUBLIC_API_BASE_URL")
        or "http://127.0.0.1:8000/api/v1"
    ).rstrip("/")
    return f"{base}/storefront/hero-design"


def pack_canonical_sha256(pack: dict[str, Any]) -> str:
    payload = json.dumps(pack, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def pack_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slide_summary(slides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    active = [s for s in slides if s.get("isActive")]
    active.sort(key=lambda s: s.get("sortOrder", 0))
    out = []
    for s in active:
        cfg = s.get("config") or {}
        bg = cfg.get("background") or {}
        out.append(
            {
                "id": s.get("id"),
                "linkedOrbKey": cfg.get("linkedOrbKey"),
                "desktopImageUrl": bg.get("imageUrl"),
                "mobileImageUrl": bg.get("mobileImageUrl"),
            }
        )
    return out


def dock_keys(pack: dict[str, Any]) -> list[str]:
    dock = pack.get("categoryDock") or {}
    cats = dock.get("categories") or []
    featured = [c for c in cats if c.get("featuredOrder") is not None]
    featured.sort(key=lambda c: c.get("featuredOrder", 0))
    return [c.get("key") for c in featured]


def main() -> int:
    api_url = sys.argv[1] if len(sys.argv) > 1 else default_api_url()
    if not STATIC_PATH.is_file():
        print(f"FAIL missing static file {STATIC_PATH}", file=sys.stderr)
        return 2

    static = json.loads(STATIC_PATH.read_text(encoding="utf-8"))
    try:
        with urllib.request.urlopen(api_url, timeout=15) as resp:
            api_body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        print(f"FAIL api fetch: {exc}", file=sys.stderr)
        return 2

    api_pack = api_body.get("pack") or {}
    report = {
        "static_file_path": str(STATIC_PATH),
        "api_url": api_url,
        "api_revision_id": api_body.get("revision_id"),
        "api_etag": api_body.get("etag"),
        "api_pack_sha256": api_body.get("pack_sha256"),
        "static_file_sha256": pack_file_sha256(STATIC_PATH),
        "static_canonical_sha256": pack_canonical_sha256(static),
        "api_canonical_sha256": pack_canonical_sha256(api_pack),
        "active_slide_count_static": len([s for s in static.get("slides", []) if s.get("isActive")]),
        "active_slide_count_api": len([s for s in api_pack.get("slides", []) if s.get("isActive")]),
        "slide_ids_static": [s.get("id") for s in static.get("slides", [])],
        "slide_ids_api": [s.get("id") for s in api_pack.get("slides", [])],
        "slides_summary_static": slide_summary(static.get("slides", [])),
        "slides_summary_api": slide_summary(api_pack.get("slides", [])),
        "dock_keys_static": dock_keys(static),
        "dock_keys_api": dock_keys(api_pack),
        "parity": {},
    }

    report["parity"]["slide_ids_match"] = report["slide_ids_static"] == report["slide_ids_api"]
    report["parity"]["dock_keys_match"] = report["dock_keys_static"] == report["dock_keys_api"]
    report["parity"]["canonical_sha256_match"] = (
        report["static_canonical_sha256"] == report["api_canonical_sha256"]
    )
    report["parity"]["api_pack_sha256_matches_api_canonical"] = (
        report["api_pack_sha256"] == report["api_canonical_sha256"]
    )
    report["parity"]["static_file_sha256_matches_api_etag"] = (
        report["static_file_sha256"] == report["api_etag"]
    )
    report["parity"]["content_parity"] = (
        report["parity"]["slide_ids_match"]
        and report["parity"]["dock_keys_match"]
        and report["parity"]["canonical_sha256_match"]
    )

    out_path = REPO_ROOT / "audit" / "hero-studio-v2-phase2c" / "HERO_SOURCE_PARITY_REPORT.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["parity"], indent=2))
    print(f"WROTE {out_path}")
    return 0 if report["parity"]["content_parity"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
