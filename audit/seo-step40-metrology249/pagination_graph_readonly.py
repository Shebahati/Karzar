#!/usr/bin/env python3
"""Step41: only follow ACTUAL SSR pagination <a href> edges, never synthesize pages."""
import collections
import concurrent.futures
import csv
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

SOURCE=Path("audit/seo-step40-metrology249/live_link_coverage_readonly.py")
spec=importlib.util.spec_from_file_location("step40_readonly",SOURCE)
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)

OUT=Path("/tmp/karzar-seo-step41-metrology249-graph")
CAP_PER_CATEGORY=28
EXPECTED_PAGES=133
TARGETS=m.load_exact_targets()
CATEGORIES=sorted({x["category_slug"] for x in TARGETS})

def parse_pagination_href(href, root):
    url=urlsplit(href)
    if url.scheme and (url.scheme!="https" or url.netloc.lower()!="www.karzartools.com"):
        return None
    if m.path_of(href)!=root:
        return None
    query=parse_qs(url.query)
    if not query:
        return 1
    if set(query)!={"page"}:
        return None
    raw=query.get("page",[])
    if len(raw)!=1 or not raw[0].isdecimal():
        return None
    page=int(raw[0])
    return page if 1<=page<=CAP_PER_CATEGORY else None

def crawl_category(slug):
    root=m.category_path(slug)
    depths={1:0}
    queue=collections.deque([1])
    product_hits={}
    page_edges=[]
    issue=[]
    while queue:
        page=queue.popleft()
        if len(page_edges)>=CAP_PER_CATEGORY:
            issue.append("CAP_REACHED")
            break
        suffix="" if page==1 else f"?page={page}"
        result=m.get(root+suffix)
        if result.status!=200:
            issue.append(f"PAGE_{page}_HTTP_{result.status}:{result.error}")
            continue
        doc=m.parse(result.text)
        if not m.safe_canonical(doc,root,page) or not m.indexable(doc,result):
            issue.append(f"PAGE_{page}_NOT_SELFCANONICAL_OR_NOINDEX")
        products=set(m.path_of(href) for href in doc.anchors if m.path_of(href).startswith("/product/"))
        if not products:issue.append(f"PAGE_{page}_EMPTY")
        for p in products:
            if p not in product_hits or depths[page]<product_hits[p][0]:
                product_hits[p]=(depths[page],page)
        destinations=set()
        for href in doc.anchors:
            other=parse_pagination_href(href,root)
            if other is None or other==page: continue
            destinations.add(other)
            if other not in depths:
                depths[other]=depths[page]+1
                queue.append(other)
        page_edges.append({"page":page,"depth":depths[page],
                           "products":len(products),"page_links":len(destinations)})
    return {"category_slug":slug,"pages_from_links":len(page_edges),
            "pagination_edges":sum(x["page_links"] for x in page_edges),
            "max_hops_to_page":max(depths.values()) if depths else 0,
            "issues":";".join(issue),"complete":not bool(issue)},product_hits

def write_csv(path, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)

def main():
    OUT.mkdir(exist_ok=True,parents=True)
    cats=[]
    maps={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        tasks={executor.submit(crawl_category,slug):slug for slug in CATEGORIES}
        for task in concurrent.futures.as_completed(tasks):
            slug=tasks[task]
            try:
                meta, found=task.result()
            except Exception as exc:
                meta={"category_slug":slug,"pages_from_links":0,
                      "pagination_edges":0,"max_hops_to_page":0,
                      "issues":f"{type(exc).__name__}:{exc}","complete":False}
                found={}
            cats.append(meta);maps[slug]=found
            print("GRAPH_CATEGORY "+json.dumps(meta,ensure_ascii=False),flush=True)

    table=[]
    for row in TARGETS:
        href=maps[row["category_slug"]].get(row["path"])
        table.append({**row,"graph_found_from_page1":bool(href),
                      "min_ssr_pagination_hops":href[0] if href else "",
                      "linking_category_page":href[1] if href else "",
                      "status":"REACHABLE_VIA_ANCHOR_GRAPH" if href else "NO_PATH_IN_BOUNDED_GRAPH"})
    table.sort(key=lambda x:(not x["graph_found_from_page1"],-int(x["min_ssr_pagination_hops"] or 0),x["category_slug"],x["product_id"]))
    cats.sort(key=lambda x:x["category_slug"])
    write_csv(OUT/"STEP41_249_ANCHOR_GRAPH_REACHABILITY.csv",table)
    write_csv(OUT/"STEP41_25_CATEGORY_GRAPH.csv",cats)
    depths=collections.Counter(x["min_ssr_pagination_hops"] for x in table if x["graph_found_from_page1"])
    summary={
        "timestamp_utc":datetime.now(timezone.utc).isoformat(),
        "scope":249,"categories":25,"expected_pages_from_step40":EXPECTED_PAGES,
        "pages_reachable_from_actual_ssr_links":sum(x["pages_from_links"] for x in cats),
        "http_get_requests":m.REQUESTS,
        "products_reachable":sum(x["graph_found_from_page1"] for x in table),
        "products_unreachable":sum(not x["graph_found_from_page1"] for x in table),
        "hop_distribution":{str(k):v for k,v in sorted(depths.items())},
        "max_pagination_hops":max(depths) if depths else None,
        "category_errors":[x for x in cats if not x["complete"]],
        "interpretation":"Page links followed only as actual raw HTML anchors; HTTP GET only, no database or deploy",
    }
    (OUT/"STEP41_SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print("STEP41_SUMMARY "+json.dumps(summary,ensure_ascii=False),flush=True)
    ok=(summary["products_reachable"]==249
        and summary["pages_reachable_from_actual_ssr_links"]==EXPECTED_PAGES
        and not summary["category_errors"])
    print("STEP41_ANCHOR_GRAPH="+("PASS" if ok else "REVIEW"),flush=True)
    return 0 if ok else 1

if __name__=="__main__":
    raise SystemExit(main())
