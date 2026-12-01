#!/usr/bin/env python3
"""Read-only, bounded post-deploy SSR reachability check for exact historical 249.

Provenance: STEP37_READONLY_RESULTS_20261201T095516Z.zip and
KARZAR_SEO_STEP38_REVIEW_PLAN_V1/02_METROLOGY_249.csv.
Cohort is historical (GSC settled 2026-11-27), NOT today's indexed/sellable set.
Only HTTP GET localhost:3000 and Docker-free. Never claim an orphaned product
from an incomplete category-only link-graph crawl.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import threading
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import Request, urlopen
import zlib

BASE = "http://127.0.0.1:3000"
PUBLIC_HOST = "www.karzartools.com"
DATA = Path(".github/seo-audits/step40-metrology249-public-paths.zlib.b64")
OUT = Path("/tmp/karzar-seo-step40-metrology249")
MAX_CAT_PAGES = 28
MAX_REQUESTS = 410
MAX_WORKERS = 4
PAGE_SIZE = 20
LOCK = threading.Lock()
REQUESTS = 0


def path_of(url: str) -> str:
    return unicodedata.normalize("NFC", unquote(urlsplit(url).path)).rstrip("/") or "/"


def category_path(slug: str) -> str:
    return "/categories/" + slug


def encoded(path: str) -> str:
    # Preserve path separators and canonical slug punctuation while encoding UTF-8.
    return quote(path, safe="/-()")


@dataclass
class Response:
    status: int
    url: str
    headers: dict
    text: str
    error: str = ""


def get(path: str) -> Response:
    global REQUESTS
    with LOCK:
        REQUESTS += 1
        if REQUESTS > MAX_REQUESTS:
            raise RuntimeError(f"REQUEST_BUDGET_EXCEEDED {REQUESTS}>{MAX_REQUESTS}")
    # Production-safe cap: only GET, bounded concurrency; no retries on 429/5xx.
    time.sleep(0.13)
    request = Request(
        BASE + encoded(urlsplit(path).path) + (("?" + urlsplit(path).query) if urlsplit(path).query else ""), method="GET",
        headers={"User-Agent": "Karzar-SEO-Step40-Readonly/1.0", "Accept": "text/html"},
    )
    try:
        with urlopen(request, timeout=24) as response:
            return Response(
                status=response.status, url=response.geturl(),
                headers={k.lower(): v for k, v in response.headers.items()},
                text=response.read(2600000).decode("utf-8", "replace"),
            )
    except HTTPError as exc:
        return Response(
            status=exc.code, url=exc.geturl(), headers={k.lower():v for k,v in exc.headers.items()},
            text="", error=f"HTTP_{exc.code}",
        )
    except (OSError, URLError) as exc:
        return Response(status=0, url="", headers={}, text="", error=f"{type(exc).__name__}:{exc}")


class HTMLLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors = []
        self.canonicals = []
        self.robots = []
    def handle_starttag(self, tag, attrs) -> None:
        d = dict(attrs)
        if tag == "a" and d.get("href"):
            self.anchors.append(d["href"])
        elif tag == "link" and "canonical" in (d.get("rel") or "").lower().split():
            self.canonicals.append(d.get("href") or "")
        elif tag == "meta" and (d.get("name") or "").lower() in ("robots", "googlebot"):
            self.robots.append(d.get("content") or "")


def parse(text: str) -> HTMLLinks:
    document = HTMLLinks()
    document.feed(text)
    return document


def safe_canonical(document: HTMLLinks, relative_path: str, page: int = 1) -> bool:
    if len(document.canonicals) != 1:
        return False
    parsed = urlsplit(document.canonicals[0])
    params = parse_qs(parsed.query)
    want_page = {} if page == 1 else {"page": [str(page)]}
    return (
        parsed.scheme == "https"
        and parsed.netloc.lower() == PUBLIC_HOST
        and path_of(document.canonicals[0]) == relative_path
        and params == want_page
        and not parsed.fragment
    )


def indexable(document: HTMLLinks, response: Response) -> bool:
    return not any("noindex" in x.lower() for x in document.robots
                   + [response.headers.get("x-robots-tag", "")])


def load_exact_targets() -> list[dict]:
    zipped = base64.b64decode(DATA.read_text("ascii").strip(), validate=True)
    records = json.loads(zlib.decompress(zipped))
    assert len(records) == 249, f"exact scope drift: {len(records)} != 249"
    targets = []
    for record in records:
        pid, path, slug, old_links = record
        assert isinstance(pid, int) and pid > 0
        assert path.startswith("/product/") and not urlsplit(path).query
        assert isinstance(slug, str) and slug and "/" not in slug
        assert isinstance(old_links, int) and old_links >= 0
        targets.append({
            "product_id": pid, "path": path_of(path),
            "category_slug": slug, "previous_sampled_inlinks": old_links,
        })
    assert len({x["product_id"] for x in targets}) == 249
    assert len({x["path"] for x in targets}) == 249
    assert len({x["category_slug"] for x in targets}) == 25
    assert sum(x["previous_sampled_inlinks"] == 0 for x in targets) == 170
    return targets


def audit_category(slug: str) -> tuple[dict, dict]:
    route = category_path(slug)
    found: dict[str, int] = {}
    pages_checked = 0
    issues = []
    termination = ""
    for page in range(1, MAX_CAT_PAGES + 1):
        suffix = "" if page == 1 else "?page=" + str(page)
        response = get(route + suffix)
        if response.status == 404:
            if page == 1:
                issues.append("FIRST_PAGE_404")
            else:
                termination = "NEXT_PAGE_404"
            break
        if response.status != 200:
            issues.append(f"PAGE_{page}_HTTP_{response.status}:{response.error[:80]}")
            break
        doc = parse(response.text)
        if not safe_canonical(doc, route, page):
            issues.append(f"PAGE_{page}_CANONICAL_MISMATCH")
        if not indexable(doc, response):
            issues.append(f"PAGE_{page}_NOINDEX")
        products = set(path_of(href) for href in doc.anchors
                       if path_of(href).startswith("/product/"))
        if not products:
            issues.append(f"PAGE_{page}_NO_SSR_PRODUCTS")
            break
        if page > 1 and not (products - set(found)):
            issues.append(f"PAGE_{page}_REPEATS_ALL_PREVIOUS_PRODUCTS")
            break
        pages_checked += 1
        for path in products:
            found.setdefault(path, page)
        # A partial page is the last page in this 20-products-per-page PLP.
        if len(products) < PAGE_SIZE:
            termination = "LAST_PARTIAL_PAGE"
            break
    else:
        issues.append(f"PAGE_CAP_{MAX_CAT_PAGES}")
    complete = not issues and bool(termination)
    return {
        "category_slug": slug,
        "pages_checked": pages_checked,
        "unique_ssr_product_links": len(found),
        "termination": termination,
        "complete": complete,
        "issues": ";".join(issues),
    }, found


def audit_product(target: dict) -> dict:
    response = get(target["path"])
    doc = parse(response.text) if response.status == 200 else HTMLLinks()
    canonical = safe_canonical(doc, target["path"])
    final_path = path_of(response.url) if response.url else ""
    return {
        "product_id": target["product_id"],
        "http_status": response.status,
        "canonical_exact_self": canonical,
        "indexable": indexable(doc, response) if response.status == 200 else False,
        "redirected_path": final_path if final_path and final_path != target["path"] else "",
        "request_error": response.error[:120],
    }


def write_csv(name: str, rows: list[dict]) -> None:
    assert rows
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    targets = load_exact_targets()
    cats = sorted(set(x["category_slug"] for x in targets))
    print("SCOPE=249 HISTORICAL_COHORT=2026-11-27 CATEGORIES=25", flush=True)
    print("READONLY=YES METHODS=HTTP_GET_ONLY DB_MUTATIONS=NONE DOCKER_MUTATIONS=NONE", flush=True)
    summaries: list[dict] = []
    links_by_cat: dict[str, dict] = {}
    # Category pages are fast, but run at most 3 concurrently.
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        tasks = {executor.submit(audit_category, slug): slug for slug in cats}
        for task in concurrent.futures.as_completed(tasks):
            slug = tasks[task]
            try:
                summary, links = task.result()
            except Exception as exc:
                summary = {"category_slug": slug, "pages_checked": 0,
                           "unique_ssr_product_links": 0, "termination": "",
                           "complete": False, "issues": f"{type(exc).__name__}:{exc}"}
                links = {}
            summaries.append(summary)
            links_by_cat[slug] = links
            print("CATEGORY_AUDIT " + json.dumps(summary, ensure_ascii=False), flush=True)

    per_page = {}
    for slug, paths in links_by_cat.items():
        for path, number in paths.items():
            per_page.setdefault(path, []).append((slug, number))
    product_http = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(audit_product, t): t["product_id"] for t in targets}
        for future in concurrent.futures.as_completed(futures):
            pid = futures[future]
            try:
                product_http[pid] = future.result()
            except Exception as exc:
                product_http[pid] = {
                    "product_id": pid, "http_status": 0, "canonical_exact_self": False,
                    "indexable": False, "redirected_path": "",
                    "request_error": f"{type(exc).__name__}:{exc}"[:120]
                }

    by_cat = {row["category_slug"]: row for row in summaries}
    detail = []
    for target in targets:
        slug = target["category_slug"]
        path = target["path"]
        belongs = links_by_cat.get(slug, {}).get(path)
        other = [(s, p) for s,p in per_page.get(path, []) if s != slug]
        current = product_http[target["product_id"]]
        healthy = (current["http_status"] == 200 and
                   current["canonical_exact_self"] and current["indexable"] and
                   not current["redirected_path"])
        if not healthy:
            state = "HOLD_TARGET_HTTP_CANONICAL_OR_ROBOTS"
        elif belongs is not None:
            state = "FOUND_ASSIGNED_CATEGORY"
        elif other:
            state = "FOUND_OTHER_SAMPLED_CATEGORY"
        elif not by_cat[slug]["complete"]:
            state = "HOLD_INCOMPLETE_CATEGORY_CRAWL"
        else:
            state = "NOT_IN_ASSIGNED_CATEGORY_SSR_PAGINATION"
        detail.append({
            **target,
            **current,
            "assigned_category_url": "https://" + PUBLIC_HOST + encoded(category_path(slug)),
            "found_in_assigned_category": belongs is not None,
            "assigned_category_page": belongs if belongs is not None else "",
            "found_in_other_scanned_category": bool(other),
            "other_sources": json.dumps(other, ensure_ascii=False),
            "assigned_category_pages_checked": by_cat[slug]["pages_checked"],
            "assigned_category_complete": by_cat[slug]["complete"],
            "status": state,
        })
    detail.sort(key=lambda t: (t["status"],-int(t["previous_sampled_inlinks"]==0),t["category_slug"],t["product_id"]))
    summaries.sort(key=lambda s:s["category_slug"])
    write_csv("STEP40_249_PRODUCT_LINK_COVERAGE.csv", detail)
    write_csv("STEP40_25_CATEGORY_CRAWL.csv", summaries)
    status_count = dict(collections.Counter(x["status"] for x in detail))
    grouped = collections.defaultdict(collections.Counter)
    for x in detail:
        grouped[x["category_slug"]][x["status"]] += 1
    old_zero = [x for x in detail if x["previous_sampled_inlinks"] == 0]
    snapshot = {
        "audit": "KARZAR_SEO_STEP40_METROLOGY249_LINK_COVERAGE_READONLY",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "cohort_source": "KARZAR_SEO_STEP38_REVIEW_PLAN_V1/02_METROLOGY_249.csv",
        "cohort_gsc_settled_through": "2026-11-27",
        "cohort_size": len(targets),
        "historical_zero_links_from_bounded_step37_sample": len(old_zero),
        "current_category_count": len(cats),
        "category_pages_checked": sum(x["pages_checked"] for x in summaries),
        "category_pages_complete": sum(x["complete"] for x in summaries),
        "product_gets_checked": len(product_http),
        "http_get_requests": REQUESTS,
        "status_counts": status_count,
        "old_zero_now_found_assigned": sum(
            x["status"]=="FOUND_ASSIGNED_CATEGORY" for x in old_zero
        ),
        "old_zero_now_missing_assigned": sum(
            x["status"]=="NOT_IN_ASSIGNED_CATEGORY_SSR_PAGINATION" for x in old_zero
        ),
        "old_zero_now_held": sum(x["status"].startswith("HOLD_") for x in old_zero),
        "category_breakdown": {k:dict(v) for k,v in sorted(grouped.items())},
        "limitations": [
            "249 rows reflect historical Google nonindexed samples, not Google's current index",
            "A missing link means absent from checked category PLP pages; it does not prove sitewide orphan",
            "Only category-based internal links assessed, not links from blog, homepage or search pages",
            "Live HTTP status does not establish DB sellability or actual Google indexing",
            "No SSH database access, no API writes, no sitemap submissions, no docker mutation",
        ],
    }
    (OUT / "STEP40_SUMMARY.json").write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding="utf-8")
    print("STEP40_COUNTS " + json.dumps({k:v for k,v in snapshot.items() if k in (
        "cohort_size","category_pages_checked","category_pages_complete",
        "product_gets_checked","http_get_requests","status_counts",
        "old_zero_now_found_assigned","old_zero_now_missing_assigned","old_zero_now_held"
    )},ensure_ascii=False),flush=True)
    print("STEP40_OUTPUT_DIR="+str(OUT),flush=True)
    if REQUESTS > MAX_REQUESTS or not all(c["complete"] for c in summaries):
        print("STEP40_AUDIT=PARTIAL_CATEGORY_CRAWL",flush=True)
        return 2
    if status_count.get("HOLD_TARGET_HTTP_CANONICAL_OR_ROBOTS",0):
        print("STEP40_AUDIT=COMPLETE_WITH_TARGET_HOLDS",flush=True)
        return 0
    print("STEP40_AUDIT=COMPLETE_READONLY",flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
