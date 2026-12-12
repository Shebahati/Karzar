#!/usr/bin/env python3
"""Karzar official SEO step 35: category empty/thin/nonessential decision evidence.

No database/API writes, no redirects, no category moves, no menu mutations.
The audit's business proxy is active + available + positive price; it is NOT a
verified paid-order/GA4 signal or a guarantee of checkout readiness.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen

INPUT = Path(sys.argv[1])
OUT = Path(sys.argv[2])
BASE_URL = "http://127.0.0.1:3000/categories/"
PUBLIC_URL = "https://www.karzartools.com/categories/"
MAX_HTTP = 160
HTTP_WORKERS = 3

class HeadInfo(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.robots = []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "link" and "canonical" in (d.get("rel") or "").lower().split():
            self.canonicals.append(d.get("href") or "")
        if tag == "meta" and (d.get("name") or "").lower() in {"robots", "googlebot"}:
            self.robots.append(d.get("content") or "")

def html_check(row):
    slug = row["slug"]
    url = BASE_URL + quote(slug, safe="-")
    target = PUBLIC_URL + quote(slug, safe="-")
    time.sleep(0.1)
    request = Request(url, method="GET", headers={"User-Agent":"Karzar-SEO-Step35-Readonly/1.0"})
    try:
        with urlopen(request, timeout=24) as response:
            status = response.status
            headers = dict(response.headers)
            body = response.read(700000).decode("utf-8", "replace")
    except HTTPError as exc:
        status, headers = exc.code, dict(exc.headers)
        body = exc.read(100000).decode("utf-8", "replace")
    except (OSError,URLError) as exc:
        return {"id":row["id"],"http_status":0,"http_error":str(exc)[:140],
                "canonical_ok":False,"noindex":None,"http_gate":"ERROR"}
    p = HeadInfo()
    try: p.feed(body)
    except Exception: pass
    can_url = urlsplit(p.canonicals[0]) if len(p.canonicals)==1 else None
    canonical = bool(
        can_url and can_url.scheme == "https"
        and can_url.netloc.lower() == "www.karzartools.com"
        and unquote(can_url.path).rstrip("/") == ("/categories/" + slug).rstrip("/")
        and not can_url.query and not can_url.fragment
    )
    xrobots = headers.get("X-Robots-Tag", "")
    noindex = any("noindex" in x.lower() for x in p.robots+[xrobots])
    empty = row["subtree_public"] == 0
    if empty:
        gate = "PASS" if status==404 else "FAIL_EMPTY_MUST_HARD_404"
    else:
        gate = "PASS" if status==200 and canonical and not noindex else "FAIL_NONEMPTY_HUB"
    return {"id":row["id"],"http_status":status,"http_error":"",
            "canonical_ok":canonical,"noindex":noindex,"http_gate":gate}

def write_csv(name, rows):
    if not rows:return
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            # Guard Excel CSV formula injection for editable fields.
            writer.writerow({key:("'"+value if isinstance(value,str) and value.startswith(("=","+","-","@")) else value)
                             for key,value in row.items()})

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    parsed = [json.loads(x) for x in INPUT.read_text("utf-8").splitlines() if x.strip()]
    meta = next((x for x in parsed if x.get("type")=="snapshot_meta"),None)
    assert meta and meta["read_only"]=="on" and meta["database"]=="karzar_staging"
    data = [x for x in parsed if x.get("type")=="category"]
    assert len(data)==meta["category_count"] and len({x["id"] for x in data})==len(data)
    assert sum(x["direct_public"] for x in data)==meta["products_public"], "public count mismatch"
    assert all(x["subtree_public"]>=x["direct_public"] and
               x["subtree_priced_available"]<=x["subtree_public"] for x in data)
    byid={x["id"]:x for x in data}
    names=defaultdict(list)
    for x in data:names[x["name"].strip().casefold()].append(x["id"])
    def pathnames(x):
        labels=[]
        seen=set()
        parent=x
        while parent is not None and parent["id"] not in seen:
            labels.append(parent["name"]); seen.add(parent["id"])
            parent=byid.get(parent["parent_id"])
        return " › ".join(reversed(labels))
    thin=[x for x in data if x["subtree_public"]<=9]
    # Check every empty/low-product hub up to a hard cap, prioritize zero and visible.
    thin.sort(key=lambda x:(x["subtree_public"],x["megamenu_hidden"],x["id"]))
    selected=thin[:MAX_HTTP]
    checks={}
    with ThreadPoolExecutor(max_workers=HTTP_WORKERS) as pool:
        futures={pool.submit(html_check,row):row["id"] for row in selected}
        for fut in as_completed(futures):
            try: check=fut.result()
            except Exception as exc:
                check={"id":futures[fut],"http_status":0,
                       "http_error":f"{type(exc).__name__}:{exc}"[:140],
                       "canonical_ok":False,"noindex":None,"http_gate":"ERROR"}
            checks[check["id"]]=check
    allrows=[]
    for row in sorted(data,key=lambda x:(x["subtree_public"],x["id"])):
        n=row["subtree_public"]
        already_hidden=row["megamenu_hidden"]
        if n==0:
            action=("KEEP_RECORD_VERIFY_NAV_HIDDEN" if already_hidden
                    else "REVIEW_HIDE_NAV_KEEP_CATEGORY_RECORD")
            rationale=("No active public products in full subtree; hard 404 is expected. "
                       "Do not redirect/merge without legacy-URL and intent evidence.")
            urgency="P1"
        elif n<=4:
            action="KEEP_AND_IMPROVE_LOW_INVENTORY"
            rationale=("Only 1-4 public products across full subtree; improve assortment, "
                       "product facts, category content and internal links before considering consolidation.")
            urgency="P1" if row["subtree_priced_available"]==0 else "P2"
        elif n<=9:
            action="KEEP_REVIEW_CATEGORY_CONTENT"
            rationale="5-9 active public products; verify commercial intent and content; no merge justified."
            urgency="P2"
        else:
            action="KEEP_CATEGORY_NO_LOW_COUNT_SIGNAL"
            rationale="10+ active public products in subtree; not a sparse-category candidate."
            urgency="MONITOR"
        if row["direct_public"]==0 and n>0 and row["direct_children"]>0:
            rationale+=" Parent node with no direct products is NOT empty."
        status=checks.get(row["id"])
        overlaps=[k for k in names[row["name"].strip().casefold()] if k!=row["id"]]
        allrows.append({
            "id":row["id"],
            "name":row["name"],
            "breadcrumb":pathnames(row),
            "parent_id":row["parent_id"] or "",
            "url":PUBLIC_URL+quote(row["slug"],safe="-"),
            "slug":row["slug"],
            "direct_children":row["direct_children"],
            "descendants":row["descendants"],
            "direct_public":row["direct_public"],
            "subtree_public":n,
            "subtree_available":row["subtree_available"],
            "subtree_priced_available":row["subtree_priced_available"],
            "subtree_unpriced_public":row["subtree_unpriced_public"],
            "megamenu_hidden":already_hidden,
            "has_meta_title":row["has_meta_title"],
            "has_meta_description":row["has_meta_description"],
            "has_image_url":row["has_image_url"],
            "sample_direct_skus":" | ".join(x["sku"] for x in row["sample_direct_products"]),
            "same_name_other_category_ids":" | ".join(map(str,overlaps)),
            "http_status":status["http_status"] if status else "",
            "http_gate":status["http_gate"] if status else "NOT_CHECKED",
            "canonical_ok":status["canonical_ok"] if status else "",
            "noindex":status["noindex"] if status else "",
            "audit_priority":urgency,
            "proposed_decision":action,
            "decision_reason":rationale,
            "gsc_url_evidence":"NOT_AVAILABLE_FOR_THIS_LIVE_SNAPSHOT",
            "paid_order_evidence":"NOT_CHECKED",
            "merge_approval":"NOT_GRANTED",
            "redirect_approval":"NOT_GRANTED",
            "category_db_mutation":"NONE"
        })
    candidate=[x for x in allrows if x["subtree_public"]<=9]
    failures=[x for x in candidate if x["http_gate"].startswith(("FAIL_","ERROR"))]
    summary={
        "audit":"KARZAR_OFFICIAL_SEO_STEP35_CATEGORIES",
        "timestamp_utc":datetime.now(timezone.utc).isoformat(),
        "db_meta":meta,
        "categories":len(data),
        "roots":sum(x["parent_id"] is None for x in data),
        "empty_subtrees":sum(x["subtree_public"]==0 for x in data),
        "empty_visible_menu":sum(x["subtree_public"]==0 and not x["megamenu_hidden"] for x in data),
        "empty_hidden_menu":sum(x["subtree_public"]==0 and x["megamenu_hidden"] for x in data),
        "parents_without_direct_but_with_descendants":sum(
            x["direct_public"]==0 and x["subtree_public"]>0 and x["direct_children"]>0 for x in data),
        "one_to_four":sum(1<=x["subtree_public"]<=4 for x in data),
        "five_to_nine":sum(5<=x["subtree_public"]<=9 for x in data),
        "ten_plus":sum(x["subtree_public"]>=10 for x in data),
        "empty_or_thin":len(candidate),
        "http_checked":len(checks),
        "http_unchecked_due_to_cap":max(0,len(thin)-len(checks)),
        "http_fail_or_error":len(failures),
        "http_status_distribution":dict(Counter(x["http_status"] for x in candidate if x["http_gate"]!="NOT_CHECKED")),
        "actions":dict(Counter(x["proposed_decision"] for x in allrows)),
        "proposed_merges":0,
        "proposed_deletions":0,
        "production_mutations":0,
        "acceptance":"REVIEW_COMPLETE_NO_PRODUCTION_CHANGES" if not failures and len(thin)<=MAX_HTTP else "HOLD_HTTP_OR_EVIDENCE",
        "limitations":[
            "Live sellable proxy means active+available+positive price, NOT confirmed paid orders or full checkout readiness",
            "Historical Google Search Console URL demand/clicks are not part of this live DB snapshot",
            "A category with no directly assigned products but nonzero subtree is NOT empty",
            "Do not merge, delete, redirect or hide categories based on counts alone",
            "No owner approval for any site/menu changes is implied",
            "HTTP check samples only categories with <=9 public products (hard cap 160)",
        ]
    }
    write_csv("STEP35_ALL_CATEGORIES_DECISION_MATRIX.csv",allrows)
    write_csv("STEP35_EMPTY_AND_THIN_REVIEW.csv",candidate)
    write_csv("STEP35_HTTP_CHECKS.csv",[
        {"id":k,**{a:b for a,b in v.items() if a!="id"}} for k,v in sorted(checks.items())
    ])
    (OUT/"STEP35_SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"STEP35_DECISIONS_FA.md").write_text(
        "# گام ۳۵: بررسی دسته‌های خالی و کم‌محصول\n\n"+
        "دامنه: تمام دسته‌های دیتابیس Production، شمارش مستقیم و کل زیرشاخه.\n\n"+
        "## آمار\n\n"+
        "\n".join(f"- {k}: {v}" for k,v in summary.items()
                  if k in {"categories","empty_subtrees","empty_visible_menu","one_to_four","five_to_nine","ten_plus","http_checked","http_fail_or_error"})+
        "\n\n## قواعد تصمیم\n\n"+
        "۱. صفر محصول کل زیرشاخه: نگهداری رکورد، کنترل HTTP 404 و بررسی عدم‌نمایش لینک منو؛ بدون حذف/ریدایرکت.\n"+
        "۲. یک تا چهار محصول: حفظ و بهبود محتوا/تنوع/قیمت/موجودی.\n"+
        "۳. پنج تا نه محصول: حفظ و بررسی کیفیت صفحه.\n"+
        "۴. ده محصول یا بیشتر: حفظ؛ شمار محصول دلیل حذف نیست.\n"+
        "۵. ادغام فقط با شواهد هم‌ارزی قصد جست‌وجو، URLهای قدیمی، دادهٔ GSC و تأیید مالک.\n\n"+
        "هیچ تغییری در دیتابیس یا Production اعمال نشده است.\n",
        encoding="utf-8"
    )
    print("STEP35_SUMMARY "+json.dumps({k:v for k,v in summary.items() if k not in ("db_meta","limitations")},ensure_ascii=False),flush=True)
    print("STEP35_HTTP_FAILURES "+json.dumps(failures[:20],ensure_ascii=False),flush=True)
    print("STEP35_OUTPUT="+str(OUT),flush=True)
    return 0 if not failures and len(thin)<=MAX_HTTP else 2

if __name__=="__main__":
    raise SystemExit(main())
