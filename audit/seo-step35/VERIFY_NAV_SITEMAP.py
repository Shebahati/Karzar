#!/usr/bin/env python3
"""Step35 read-only: sitemap contract and actual SSR href exposure for all zero-count categories."""
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import time
import unicodedata
from urllib.error import HTTPError,URLError
from urllib.parse import quote,unquote,urlsplit
from urllib.request import Request,urlopen
import xml.etree.ElementTree as ET

INPUT=Path(sys.argv[1])
OUT=Path(sys.argv[2])
HOST="http://127.0.0.1:3000"
def normalize(url):
    return unicodedata.normalize("NFC",unquote(urlsplit(url).path)).rstrip("/") or "/"

class Anchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href","")
            if href:self.links.append(href)

def read_url(path):
    time.sleep(0.10)
    r=Request(HOST+path,method="GET",headers={"User-Agent":"Karzar-SEO-Step35-NavSitemap-Readonly"})
    try:
        with urlopen(r,timeout=22) as resp:
            return resp.status, resp.read(1500000).decode("utf-8","replace"), ""
    except HTTPError as exc:
        return exc.code,exc.read(50000).decode("utf-8","replace"),"HTTP_ERROR"
    except (OSError,URLError) as exc:
        return 0,"",str(exc)[:100]

def main():
    parsed=[json.loads(line) for line in INPUT.read_text("utf-8").splitlines() if line.strip()]
    meta=next(r for r in parsed if r.get("type")=="snapshot_meta")
    assert meta["read_only"]=="on"
    rows=[r for r in parsed if r.get("type")=="category"]
    assert len(rows)==meta["category_count"]
    byid={r["id"]:r for r in rows}
    empty={normalize("/categories/"+r["slug"]):r["id"] for r in rows if r["subtree_public"]==0}
    nonempty={normalize("/categories/"+r["slug"]):r["id"] for r in rows if r["subtree_public"]>0}
    status,xml,error=read_url("/sitemaps/categories.xml")
    observed=set()
    if status==200:
        tree=ET.fromstring(xml)
        for loc in tree.findall(".//{*}loc"):
            if loc.text:observed.add(normalize(loc.text))
    missing=sorted(set(nonempty)-observed)
    unwanted_empty=sorted(set(empty)&observed)
    unexpected=sorted(observed-set(nonempty))
    parents={r["parent_id"] for r in rows if r["subtree_public"]==0 and r["parent_id"] is not None}
    public_parents=sorted((byid[p] for p in parents if p in byid and byid[p]["subtree_public"]>0),key=lambda x:x["id"])
    pages=["/","/catalog","/categories"]+["/categories/"+quote(p["slug"],safe="-") for p in public_parents]
    surfaces=[]
    hits=[]
    for page in pages:
        code,html,err=read_url(page)
        p=Anchors()
        if code==200:p.feed(html)
        hit=[{"target_category_id":empty[normalize(h)],"href":h}
             for h in p.links if normalize(h) in empty]
        surfaces.append({"path":page,"status":code,"num_anchor_links":len(p.links),"empty_links":len(hit),"error":err})
        if hit:
            hits.append({"source":page,"matches":hit})
    summary={
        "db_category_count":len(rows),
        "db_empty_count":len(empty),
        "db_nonempty_count":len(nonempty),
        "category_sitemap_http":status,
        "category_sitemap_urls":len(observed),
        "missing_nonempty_sitemap":missing,
        "unexpected_sitemap_urls":unexpected,
        "empty_sitemap_urls":unwanted_empty,
        "site_surfaces_tested":surfaces,
        "empty_href_findings":hits,
        "errors":[],
        "scope":"read-only GET /sitemaps/categories.xml plus 3 browse routes and nonempty parents of zero-count categories",
        "limits":"SSR HTML only; runtime client-rendered navigation inferred additionally from source filter tests",
        "production_mutations":0,
    }
    if status!=200:summary["errors"].append("SITEMAP_HTTP_NOT_200")
    if missing:summary["errors"].append("NONEMPTY_CATEGORY_MISSING_SITEMAP")
    if unexpected:summary["errors"].append("SITEMAP_UNKNOWN_CATEGORY")
    if unwanted_empty:summary["errors"].append("EMPTY_CATEGORY_IN_SITEMAP")
    if hits:summary["errors"].append("EMPTY_CATEGORY_LINKED_FROM_SSR")
    if any(x["status"]!=200 for x in surfaces):summary["errors"].append("BROWSE_SURFACE_NON_200")
    (OUT/"STEP35_NAV_SITEMAP_SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print("STEP35_NAV_SITEMAP_SUMMARY "+json.dumps({k:v for k,v in summary.items() if k not in ("site_surfaces_tested","scope","limits")},ensure_ascii=False),flush=True)
    print("STEP35_NAV_SURFACES "+json.dumps(surfaces,ensure_ascii=False),flush=True)
    print("STEP35_NAV_SITEMAP_AUDIT="+("PASS" if not summary["errors"] else "FAIL"),flush=True)
    return 0 if not summary["errors"] else 1

if __name__=="__main__":
    raise SystemExit(main())
