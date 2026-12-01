#!/usr/bin/env python3
"""Step42: read-only, bounded DASQUA-27 PDP and brand-hub SEO evidence.

No writes to API, DB, shop or files outside /tmp audit outputs.
Do NOT infer Google indexing or production DB sellability.
"""
import collections
import concurrent.futures
import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:3000"
ORIGIN = "https://www.karzartools.com"
BRAND_PATH = "/brands/dasqua-|-داسکوا"
INPUT = Path("audit/seo-step42-dasqua27/COHORT_27.json")
OUT = Path("/tmp/karzar-seo-step42-dasqua27")
MAX_REQUESTS = 90
MAX_BRAND_PAGES = 45
LOCK = threading.Lock()
REQUESTS = 0


def path_of(url):
    return unquote(urlsplit(url).path).rstrip("/") or "/"


def get(path):
    global REQUESTS
    with LOCK:
        REQUESTS += 1
        if REQUESTS > MAX_REQUESTS:
            raise RuntimeError("GET_BUDGET_EXCEEDED")
    time.sleep(0.12)
    parsed = urlsplit(path)
    route = quote(parsed.path, safe="/-()")
    uri = BASE + route + ("?" + parsed.query if parsed.query else "")
    request = Request(uri, method="GET", headers={"User-Agent":"Karzar-SEO-Step42-Readonly/1.0", "Accept":"text/html"})
    try:
        with urlopen(request, timeout=22) as response:
            return response.status, {k.lower():v for k,v in response.headers.items()}, response.read(4000000).decode("utf-8","replace"), ""
    except HTTPError as error:
        return error.code, {k.lower():v for k,v in error.headers.items()}, "", f"HTTP_{error.code}"
    except (OSError,URLError) as error:
        return 0, {}, "", f"{type(error).__name__}:{error}"


VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}

class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.title=[]
        self.h1=[]
        self.meta=[]
        self.canonicals=[]
        self.robots=[]
        self.anchors=[]
        self.jsonlds=[]
        self.jsonbuf=None
        self.visible_main=[]
        self.main_images=0
        self.main_h2=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="a" and attrs.get("href"):
            self.anchors.append(attrs["href"])
        if tag=="link" and "canonical" in (attrs.get("rel") or "").lower().split():
            self.canonicals.append(attrs.get("href") or "")
        if tag=="meta" and (attrs.get("name") or "").lower() == "description":
            self.meta.append(attrs.get("content") or "")
        if tag=="meta" and (attrs.get("name") or "").lower() in ("robots","googlebot"):
            self.robots.append(attrs.get("content") or "")
        if tag=="script" and (attrs.get("type") or "").lower()=="application/ld+json":
            self.jsonbuf=[]
        if tag=="img" and "main" in self.stack and attrs.get("src"):
            self.main_images+=1
        if tag=="h2" and "main" in self.stack:
            self.main_h2+=1
        if tag not in VOID: self.stack.append(tag)
    def handle_endtag(self,tag):
        if tag=="script" and self.jsonbuf is not None:
            raw="".join(self.jsonbuf)
            try:self.jsonlds.append(json.loads(raw))
            except json.JSONDecodeError:self.jsonlds.append({"bad_jsonld":True})
            self.jsonbuf=None
        if tag in self.stack:
            idx=len(self.stack)-1-self.stack[::-1].index(tag)
            self.stack=self.stack[:idx]
    def handle_data(self,data):
        if not data.strip(): return
        if self.jsonbuf is not None:
            self.jsonbuf.append(data)
        if "script" in self.stack or "style" in self.stack:
            return
        if "title" in self.stack: self.title.append(data)
        if "h1" in self.stack: self.h1.append(data)
        if "main" in self.stack: self.visible_main.append(data)


def parse(text):
    p=Document();p.feed(text);return p


def canonical(doc,expected_path, expected_page=1):
    if len(doc.canonicals)!=1:return False
    uri=urlsplit(doc.canonicals[0])
    page=parse_qs(uri.query)
    return (uri.scheme=="https" and uri.netloc.lower()=="www.karzartools.com"
            and path_of(doc.canonicals[0])==expected_path
            and page==({} if expected_page==1 else {"page":[str(expected_page)]})
            and not uri.fragment)


def noindex(doc,headers):
    return any("noindex" in word.lower() for word in doc.robots+[headers.get("x-robots-tag","")])


def all_nodes(value):
    if isinstance(value,list):
        for item in value:yield from all_nodes(item)
    elif isinstance(value,dict):
        yield value
        if isinstance(value.get("@graph"),list):
            yield from all_nodes(value["@graph"])


def product_schema(doc):
    for ld in doc.jsonlds:
        for node in all_nodes(ld):
            kind=node.get("@type","")
            if kind=="Product" or isinstance(kind,list) and "Product" in kind:
                return node
    return {}


def count_words(value):
    return len(re.findall(r"[\w\u0600-\u06ff]+",value or "",flags=re.UNICODE))


def audit_product(target):
    route=target["public_path"]
    status,headers,html,error=get(route)
    p=parse(html)
    schema=product_schema(p)
    image=schema.get("image",[])
    image_count=len(image) if isinstance(image,list) else int(bool(image))
    description=schema.get("description","") if isinstance(schema.get("description"),str) else ""
    desc_meta=p.meta[0] if p.meta else ""
    title=" ".join(p.title).strip()
    h1=" ".join(p.h1).strip()
    content=" ".join(p.visible_main).strip()
    offer=schema.get("offers")
    sku=str(schema.get("sku") or "")
    brand=schema.get("brand",{})
    brand_name=brand.get("name","") if isinstance(brand,dict) else ""
    return {
        "product_id":target["product_id"], "sku":target["sku"],
        "route":route, "category":target["assigned_category"],
        "historical_hops":target["historic_pagination_hops"],
        "status":status, "error":error,
        "canonical":canonical(p,route),
        "indexable":not noindex(p,headers) if status==200 else False,
        "meta_title_len":len(title), "meta_description_len":len(desc_meta),
        "h1_present":bool(h1), "h1_text":h1[:250],
        "jsonld_product":bool(schema),
        "jsonld_sku_matches":sku==target["sku"],
        "jsonld_brand_name":brand_name[:100],
        "jsonld_product_description_chars":len(description),
        "jsonld_product_description_is_name":bool(description and description.strip()==str(schema.get("name","")).strip()),
        "jsonld_image_count":image_count,
        "jsonld_offer_present":bool(offer),
        "main_visible_words_approx":count_words(content),
        "main_h2_count":p.main_h2,
        "main_img_tags":p.main_images,
        "pdp_internal_product_anchors":len({path_of(a) for a in p.anchors if path_of(a).startswith("/product/")}),
    }


def pagination_target(href):
    uri=urlsplit(href)
    if uri.scheme and (uri.scheme!="https" or uri.netloc.lower()!="www.karzartools.com"):
        return None
    if path_of(href)!=BRAND_PATH:return None
    q=parse_qs(uri.query)
    if not q:return 1
    if set(q)!={"page"} or len(q["page"])!=1 or not q["page"][0].isdecimal():
        return None
    number=int(q["page"][0])
    return number if 1<=number<=MAX_BRAND_PAGES else None


def audit_brand_graph(target_paths):
    depth={1:0}
    queue=collections.deque([1])
    hits={}
    checked=[]
    errors=[]
    while queue and len(checked)<MAX_BRAND_PAGES:
        page=queue.popleft()
        route=BRAND_PATH + (f"?page={page}" if page>1 else "")
        status,headers,html,error=get(route)
        if status!=200:
            errors.append(f"BRAND_PAGE_{page}_HTTP_{status}:{error}")
            continue
        p=parse(html)
        if not canonical(p,BRAND_PATH,page) or noindex(p,headers):
            errors.append(f"BRAND_PAGE_{page}_CANONICAL_OR_NOINDEX")
        products=set(path_of(a) for a in p.anchors if path_of(a).startswith("/product/"))
        for product in products & target_paths:
            old=hits.get(product)
            if old is None or depth[page]<old[0]:
                hits[product]=(depth[page],page)
        for href in p.anchors:
            target=pagination_target(href)
            if target is not None and target not in depth:
                depth[target]=depth[page]+1; queue.append(target)
        checked.append({"page":page,"depth":depth[page],"ssr_product_links":len(products),"target_product_hits":len(products&target_paths)})
    if queue: errors.append("BRAND_PAGE_CAP_REACHED")
    return {"brand_path":BRAND_PATH,"pages_checked":len(checked),
            "pages_discovered":len(depth),"category":"Dasqua","issues":errors,
            "target_count_found":len(hits),"page_details":checked},hits


def write_csv(filename,rows):
    with (OUT/filename).open("w",encoding="utf-8-sig",newline="") as file:
        w=csv.DictWriter(file,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    data=json.loads(INPUT.read_text("utf-8"))
    targets=data["products"]
    assert data["scope"]==27 and len(targets)==27
    assert len({x["sku"] for x in targets})==27
    print("STEP42_SCOPE=27 brand=DASQUA readonly=yes",flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(audit_product,targets))
    brand,hits=audit_brand_graph({x["public_path"] for x in targets})
    for row in results:
        found=hits.get(row["route"])
        row["brand_graph_found"]=bool(found)
        row["brand_graph_min_pagination_hops"]=found[0] if found else ""
        row["brand_graph_page"]=found[1] if found else ""
        row["needs_content_review"]=(
            row["status"]!=200 or not row["canonical"] or not row["indexable"]
            or not row["jsonld_product"] or not row["jsonld_sku_matches"]
            or not row["h1_present"] or row["meta_title_len"]==0 or row["meta_description_len"]==0
            or row["jsonld_image_count"]==0
            or row["jsonld_product_description_chars"]<60
        )
    results.sort(key=lambda x:(not x["needs_content_review"],x["historical_hops"]*-1,x["product_id"]))
    write_csv("STEP42_DASQUA27_PDP_AND_BRAND_AUDIT.csv",results)
    summary={
        "timestamp_utc":datetime.now(timezone.utc).isoformat(),
        "scope":27,"get_requests":REQUESTS,
        "good_http":sum(x["status"]==200 for x in results),
        "good_canonicals":sum(x["canonical"] for x in results),
        "indexable":sum(x["indexable"] for x in results),
        "h1_present":sum(x["h1_present"] for x in results),
        "jsonld_product":sum(x["jsonld_product"] for x in results),
        "jsonld_sku_matches":sum(x["jsonld_sku_matches"] for x in results),
        "jsonld_image_present":sum(x["jsonld_image_count"]>0 for x in results),
        "jsonld_description_ge_60_chars":sum(x["jsonld_product_description_chars"]>=60 for x in results),
        "meta_description_present":sum(x["meta_description_len"]>0 for x in results),
        "meta_title_present":sum(x["meta_title_len"]>0 for x in results),
        "jsonld_offers":sum(x["jsonld_offer_present"] for x in results),
        "approx_main_text_words_min":min(x["main_visible_words_approx"] for x in results),
        "approx_main_text_words_median":sorted(x["main_visible_words_approx"] for x in results)[13],
        "requires_content_review_count":sum(x["needs_content_review"] for x in results),
        "brand_graph":brand,
        "scope_limitations":[
            "Public HTML evidence only; no GSC URL Inspection results or current indexing state",
            "A short JSON-LD description is a review signal, not proof of thin content",
            "Brand crawl covers pages reached by SSR links up to 45; no sitewide orphan verdict",
            "No write to Production, DB, API, Search Console or Admin",
            "All 27 were sellable only in the historical snapshot; current sellability was not reread",
        ],
    }
    (OUT/"STEP42_SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"STEP42_BRAND_GRAPH.json").write_text(json.dumps(brand,ensure_ascii=False,indent=2),encoding="utf-8")
    print("STEP42_SUMMARY "+json.dumps({k:v for k,v in summary.items() if k not in ("brand_graph","scope_limitations")},ensure_ascii=False),flush=True)
    print("STEP42_BRAND_GRAPH "+json.dumps({k:v for k,v in brand.items() if k!="page_details"},ensure_ascii=False),flush=True)
    print("STEP42_OUTPUT="+str(OUT),flush=True)
    print("PRODUCTION_MUTATIONS=NONE DB_MUTATIONS=NONE API_MUTATIONS=NONE",flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
