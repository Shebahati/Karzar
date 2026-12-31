#!/usr/bin/env python3
"""ADR-012 guarded PDF-derived catalog price update. Private inputs are never Git files."""
from __future__ import annotations

import argparse
import fcntl
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOCAL_API = "http://127.0.0.1:8010/api/v1"
STAGING_PROJECT = "karzar_catalog_staging"
STAGING_DB = "karzar_catalog_staging"
LIVE_DB = "karzar_staging"
MUTABLE = {"base_price", "updated_at", "last_price_log_id", "last_change_log_id"}
SOURCE_PATHS = {
    "app/api/endpoints/products_admin.py",
    "app/services/product_service.py",
    "app/schemas/product.py",
    "app/services/hesabfa/item_push.py",
    "app/crud/product.py",
    "app/api/deps.py",
}
TASK = "KARZAR_PRICE_APPLY_20261230"
TARGET_COUNT = 340
EXCLUDED_IDS = {5877, 5878}
ALLOWED_BRANDS = {"4", "13", "33"}
INPUT_CANDIDATES_SHA256 = "050ceb02fc9cb9261acdf3868c89c2274633e19c4c2d01741d48a05d950c7112"
APPROVED_MANIFEST_SHA256 = "3e732366b38382b370bf0f4f858375e120821d6aa759ee98ad5aa8f36b06f36d"
TICKET = "756"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def utc():
    return datetime.now(UTC).isoformat()


def money(value):
    if value is None or value == "":
        return None
    d = Decimal(str(value))
    require(d.is_finite(), "Nonfinite price")
    return d


def read_pinned(path, digest):
    require(bool(HEX64.fullmatch(digest or "")), "Explicit SHA-256 required")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "Private input checksum mismatch")
    return json.loads(raw)


def load_inputs(args):
    p = read_pinned(args.profile, args.profile_sha256)
    require(p.get("version") == 1, "Unsupported private profile")
    require(p.get("task") == TASK and p.get("ticket") == TICKET, "Unexpected task or ticket")
    require(p.get("target_count") == TARGET_COUNT, "Unexpected approved target count")
    require(p.get("input_candidates_sha256") == INPUT_CANDIDATES_SHA256, "Input candidate checksum mismatch")
    require(set(p.get("excluded_ids") or []) == {str(x) for x in EXCLUDED_IDS}, "Excluded ID set mismatch")
    require(set(p.get("allowed_brand_ids") or []) == ALLOWED_BRANDS, "Allowed brand set mismatch")
    require(set(p["runtime_source_sha256"]) == SOURCE_PATHS, "Incomplete code hash scope")
    require(all(HEX64.fullmatch(v) for v in p["runtime_source_sha256"].values()), "Bad code hash")
    require(bool(HEX40.fullmatch(p["live_revision"])), "Bad approved revision")
    require(bool(re.fullmatch(r"sha256:[0-9a-f]{64}", p["live_image"])), "Bad approved image")
    require(p["live_db_identity"][0] == LIVE_DB and p["live_db_identity"][-1] == "on",
            "Bad approved DB identity")
    require(p["live_compose_root"] == "/opt/karzar/Karzar", "Bad approved compose root")
    require(isinstance(p.get("source_pdf_sha256"), dict) and p["source_pdf_sha256"]
            and all(HEX64.fullmatch(v) for v in p["source_pdf_sha256"].values()), "Bad source PDF hashes")
    require(p.get("manifest_sha256") == APPROVED_MANIFEST_SHA256, "Unapproved manifest checksum")
    m = read_pinned(args.manifest, APPROVED_MANIFEST_SHA256)
    require(m.get("task") == TASK and m.get("input_candidates_sha256") == INPUT_CANDIDATES_SHA256,
            "Manifest task or input checksum mismatch")
    require(set(m.get("excluded_ids") or []) == {str(x) for x in EXCLUDED_IDS}, "Manifest exclusion mismatch")
    require(m.get("source_pdf_sha256") == p["source_pdf_sha256"], "Manifest source hash mismatch")
    rows = m["targets"]
    require(len(rows) == p["target_count"] == TARGET_COUNT, "Target count mismatch")
    require(all(len({r[k] for r in rows}) == len(rows) for k in ("product_id", "sku")),
            "Duplicate manifest identity")
    require({int(r["product_id"]) for r in rows}.isdisjoint(EXCLUDED_IDS), "Excluded identity present")
    for r in rows:
        pid = r["product_id"]
        require(pid == str(int(pid)) and int(pid) > 0, "Invalid product ID")
        require(r["brand_id"] in ALLOWED_BRANDS and bool(r.get("sku")) and bool(r.get("slug")),
                "Catalog identity mismatch")
        require(r.get("source_currency") == "IRR" and HEX64.fullmatch(r.get("source_sha256") or "")
                and p["source_pdf_sha256"].get(r.get("source")) == r["source_sha256"],
                "Source hash mismatch")
        new = money(r["new_price_toman"])
        rial = money(r["pdf_list_rial"])
        require(new is not None and new > 0 and rial is not None and rial > 0 and rial / 10 == new,
                "Price or currency mismatch")
        old = money(r["old_price_toman"])
        require(old is not None and old > 0 and old != new, "Unexpected old price")
        require(not r["original_price_toman"] and r["is_active"] == "t"
                and r["is_available"] in {"t", "f"}, "Unexpected commerce flags")
        require(r.get("approval_rule") == "LIST_RIAL_DIV_10_NO_CASH_DISCOUNT_INCLUDES_DECREASES",
                "Unapproved retail policy")
    require(sum(bool(r["old_price_toman"]) for r in rows) == p["priced_count"] == TARGET_COUNT,
            "Price cohort mismatch")
    return p, m, {int(r["product_id"]): r for r in rows}


def fresh(manifest):
    require(manifest.get("task") == TASK and manifest.get("input_candidates_sha256") == INPUT_CANDIDATES_SHA256,
            "Frozen PDF source binding missing")


def command(args, *, input_text=None, timeout=120, cwd=None, env=None):
    result = subprocess.run(args, input=input_text, text=True, capture_output=True,
                            timeout=timeout, cwd=cwd, env=env, check=False)
    require(result.returncode == 0, f"{args[0]} failed (exit {result.returncode})")
    return result.stdout.strip()


def docker(*args):
    return command(["docker", *args])


def inspect(container):
    rows = json.loads(docker("inspect", container))
    require(len(rows) == 1 and rows[0]["State"]["Running"], "Container unavailable")
    return rows[0]


def environment(info):
    return dict(x.split("=", 1) for x in info["Config"]["Env"] if "=" in x)


def container_for(service):
    ids = docker("ps", "-q", "--filter", f"label=com.docker.compose.project={STAGING_PROJECT}",
                 "--filter", f"label=com.docker.compose.service={service}").splitlines()
    require(len(ids) == 1, f"Exactly one running isolated {service} required")
    return ids[0]


def false_flag(value):
    return str(value).lower() in {"false", "0", "no", "off"}


def isolation_guard(api, db, profile):
    a, d = environment(api), environment(db)
    require(api["Name"].lstrip("/") != "lathe_api" and db["Name"].lstrip("/") != "lathe_postgres",
            "Live container refused")
    for info, service in ((api, "app"), (db, "db")):
        labels = info["Config"]["Labels"]
        require(labels.get("com.docker.compose.project") == STAGING_PROJECT
                and labels.get("com.docker.compose.service") == service, "Wrong Compose identity")
        require(set(info["NetworkSettings"]["Networks"]) == {"karzar_catalog_staging_net"},
                "Isolated network mismatch")
    require(a.get("KARZAR_DATA_PLANE") == a.get("KARZAR_MEDIA_PLANE") == "catalog_staging"
            and a.get("POSTGRES_SERVER") == "db" and a.get("POSTGRES_DB") == STAGING_DB
            and d.get("POSTGRES_DB") == STAGING_DB
            and a.get("POSTGRES_USER") == d.get("POSTGRES_USER") == STAGING_DB, "Isolated DB mismatch")
    for flag in ("HESABFA_ENABLED", "POSTEX_ENABLED", "PURCHASE_CHECKOUT_ENABLED"):
        require(false_flag(a.get(flag)), f"Isolated {flag} must be disabled")
    require(a.get("DISABLE_BACKGROUND_WORKERS") == "1"
            and a.get("PAYMENT_PROVIDER") == "mock", "Rehearsal worker or payment isolation missing")
    ports = api["NetworkSettings"]["Ports"].get("8000/tcp")
    require(ports == [{"HostIp": "127.0.0.1", "HostPort": "8010"}], "API is not isolated loopback")
    for info, destination, name in (
        (api, "/app/data/uploads", "karzar_catalog_staging_uploads"),
        (db, "/var/lib/postgresql/data", "karzar_catalog_staging_postgres_data"),
    ):
        mounts = [m for m in info["Mounts"] if m["Destination"] == destination]
        require(len(mounts) == 1 and mounts[0]["Type"] == "volume" and mounts[0].get("Name") == name,
                "Isolated volume mismatch")
    require(db["Id"] != api["Id"] and profile["live_db_identity"][0] != STAGING_DB, "Identity overlap")


def parse_snapshot(raw):
    rows = [json.loads(line) for line in raw.splitlines()]
    require(bool(rows) and all(type(x.get("total")) is int and x["total"] == len(rows)
                              and isinstance(x.get("row"), dict) for x in rows), "Snapshot row-count mismatch")
    result = {int(x["row"]["id"]): x["row"] for x in rows}
    require(len(result) == len(rows), "Duplicate snapshot IDs or mappings")
    return result


def resolve_destination(plane, explicit_base):
    """Category A defaults to loopback; live has no destination default."""
    if plane == "catalog_staging":
        require(explicit_base in (None, "", LOCAL_API), "Category A must target isolated loopback")
        return LOCAL_API
    require(plane == "live" and bool(explicit_base), "Explicit live KARZAR_API_BASE required")
    require(explicit_base == explicit_base.strip() and not any(c.isspace() for c in explicit_base),
            "Malformed live API destination")
    parsed = urlsplit(explicit_base)
    require(parsed.scheme == "https" and parsed.netloc == "api.karzartools.com"
            and parsed.path == "/api/v1" and not parsed.query and not parsed.fragment
            and parsed.geturl() == explicit_base, "Unapproved live API destination")
    return explicit_base


def require_local_docker():
    # An SSH/TCP Docker context could validate one host while loopback HTTP
    # targets another. Never use a remote Docker context for this job.
    host = os.environ.get("DOCKER_HOST")
    require(host is None or host.startswith("unix://"), "Remote Docker host refused")
    active = docker("context", "show")
    endpoint = docker("context", "inspect", active, "--format", "{{.Endpoints.docker.Host}}")
    require(endpoint.startswith("unix://"), "Remote Docker context refused")


class Runtime:
    def __init__(self, plane, profile):
        self.base = resolve_destination(plane, os.environ.get("KARZAR_API_BASE"))
        require_local_docker()
        self.plane = plane
        self.profile = profile
        self.api_id = container_for("app") if plane == "catalog_staging" else "lathe_api"
        self.db_id = container_for("db") if plane == "catalog_staging" else "lathe_postgres"
        self.db_name = STAGING_DB if plane == "catalog_staging" else LIVE_DB

    def sql(self, sql):
        return command(["docker", "exec", "-i", "-e", "PGOPTIONS=-c default_transaction_read_only=on",
                        self.db_id, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
                        "-U", self.db_name, "-d", self.db_name],
                       input_text="BEGIN READ ONLY; SET LOCAL statement_timeout='45s';\n"
                                  + sql + "\nROLLBACK;")

    def verify_identity(self):
        p = self.profile
        api, db = inspect(self.api_id), inspect(self.db_id)
        env = environment(api)
        ident = json.loads(self.sql(
            "SELECT json_build_array(current_database(),current_user,"
            "(SELECT version_num FROM alembic_version),"
            "(SELECT system_identifier::text FROM pg_control_system()),"
            "current_setting('transaction_read_only'));"))
        require(ident[-1] == "on", "Read-only SQL guard missing")
        image = api["Image"]
        revision = docker("image", "inspect", image, "--format",
                          '{{index .Config.Labels "org.opencontainers.image.revision"}}')
        if self.plane == "catalog_staging":
            isolation_guard(api, db, p)
            require(ident[:3] == [STAGING_DB, STAGING_DB, p["live_db_identity"][2]]
                    and ident[3] != p["live_db_identity"][3], "Isolated schema/cluster identity mismatch")
            require(self.sql("SELECT plane FROM environment_identity WHERE id=1;") == "catalog_staging",
                    "Isolated DB sentinel absent")
            require(self.sql("SELECT (SELECT count(*) FROM orders)+(SELECT count(*) FROM payment_transactions);") == "0",
                    "Rehearsal DB contains commerce records; use sanitized catalog-only seed")
        else:
            require(ident == p["live_db_identity"] and revision == p["live_revision"]
                    and image == p["live_image"], "Live approved DB/API identity mismatch")
            require(env.get("POSTGRES_SERVER") == "db" and env.get("POSTGRES_DB") == LIVE_DB
                    and env.get("POSTGRES_USER") == LIVE_DB
                    and env.get("KARZAR_DATA_PLANE") in (None, "", "live"), "Live API DB config mismatch")
            root = api["Config"]["Labels"].get("com.docker.compose.project.working_dir")
            require(root == p["live_compose_root"], "Live compose root mismatch")
            compose_db = command(["docker", "compose", "-f", root + "/docker-compose.yml", "ps", "-q", "db"])
            require(compose_db == db["Id"], "Live compose DB mismatch")
        paths = sorted(SOURCE_PATHS)
        raw = docker("exec", self.api_id, "sha256sum", *["/app/" + k for k in paths])
        hashes = {line.split()[1].removeprefix("/app/"): line.split()[0] for line in raw.splitlines()}
        require(hashes == p["runtime_source_sha256"], "Runtime price path source drift")
        return {"plane": self.plane, "db_identity": ident, "api_id": api["Id"],
                "db_id": db["Id"], "api_image": image, "revision": revision, "source_hashes": hashes}

    def snapshot(self, ids=None):
        where = "" if ids is None else "WHERE p.id IN (" + ",".join(str(int(x)) for x in ids) + ")"
        sql = """SELECT jsonb_build_object('total',count(*) OVER (), 'row',to_jsonb(q)) FROM (
SELECT p.id,p.sku,p.name,p.slug,p.brand_id,p.category_id,p.manufacturer_code,
       p.base_price::text AS base_price,p.original_price::text AS original_price,p.is_active,p.is_available,
       p.deleted_at::text AS deleted_at,p.updated_at::text AS updated_at,
       COALESCE(p.specifications->>'source_url','') AS source_url,
       COALESCE(p.specifications#>>'{source,url}','') AS source_nested_url,
       COALESCE(p.specifications#>>'{source,source_url}','') AS source_nested_source_url,
       COALESCE(p.specifications#>>'{provenance,source_url}','') AS provenance_url,
       md5((to_jsonb(p)-'base_price'-'updated_at')::text) AS stable_hash,
       (h.id IS NOT NULL AND COALESCE(btrim(h.hesabfa_code),'')<>'' AND h.sku=p.sku) AS safe_mapping,
       CASE WHEN h.id IS NULL THEN NULL ELSE md5(to_jsonb(h)::text) END AS mapping_hash,
       (SELECT max(l.id) FROM product_change_logs l WHERE l.product_id=p.id AND l.field_name='base_price') AS last_price_log_id,
       (SELECT max(l.id) FROM product_change_logs l WHERE l.product_id=p.id) AS last_change_log_id
FROM products p LEFT JOIN hesabfa_item_mappings h ON h.product_id=p.id
""" + where + """) q ORDER BY q.id;"""
        result = parse_snapshot(self.sql(sql))
        if ids is not None:
            require(set(result) == {int(x) for x in ids}, "Missing target row")
        return result

    def log_after(self, pid, before, after, wanted):
        sql = f"""SELECT COALESCE(jsonb_agg(jsonb_build_object('id',id,'old_value',old_value,
'new_value',new_value,'field_name',field_name,'reason',reason,'actor_user_id',actor_user_id)
ORDER BY id),'[]') FROM product_change_logs WHERE product_id={int(pid)}
AND id>{int(before['last_change_log_id'] or 0)};"""
        logs = json.loads(self.sql(sql))
        require(len(logs) == 1, "Unexpected new audit-log count")
        log = logs[0]
        require(log["id"] == after["last_price_log_id"] == after["last_change_log_id"]
                and log["field_name"] == "base_price" and log["reason"] == "product_update"
                and log["actor_user_id"] is not None
                and money(log["old_value"]) == money(before["base_price"])
                and money(log["new_value"]) == money(wanted), "Audit-log mismatch")
        return log["id"]


def baseline_diff(t, r):
    errors = []
    for field in ("sku", "name", "slug", "manufacturer_code"):
        if (r.get(field) or "") != (t[field] or ""):
            errors.append(field)
    for field in ("brand_id", "category_id"):
        if str(r.get(field)) != t[field]:
            errors.append(field)
    for field, key in (("base_price", "old_price_toman"), ("original_price", "original_price_toman")):
        if money(r.get(field)) != money(t[key]):
            errors.append(field)
    if datetime.fromisoformat(r["updated_at"]) != datetime.fromisoformat(t["updated_at"]):
        errors.append("updated_at")
    for field in ("is_active", "is_available"):
        if r[field] != (t[field] == "t"):
            errors.append(field)
    if r["deleted_at"] is not None:
        errors.append("deleted_at")
    return errors


def preflight(rt, targets):
    identity = rt.verify_identity()
    before = rt.snapshot()
    require(len(before) >= (6000 if rt.plane == "live" else len(targets)), "Unexpected catalog size")
    issues = {}
    for pid, row in targets.items():
        errors = baseline_diff(row, before[pid]) if pid in before else ["missing"]
        if errors:
            issues[str(pid)] = errors
    report = {"status": "PASS_READONLY" if not issues else "HOLD", "identity": identity,
              "target_count": len(targets), "baseline_matched": len(targets) - len(issues),
              "catalog_rows": len(before), "mapped_targets": sum(bool(before.get(pid, {}).get("safe_mapping"))
                                                               for pid in targets),
              "issues": issues, "db_writes": 0, "price_writes": 0}
    return report, before


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())


def journal(path, event):
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"utc": utc(), **event}, ensure_ascii=False) + "\n")
        file.flush()
        os.fsync(file.fileno())


def run_dir():
    os.umask(0o077)
    result = Path(tempfile.mkdtemp(prefix="KARZAR_PDF_PRICE_RUN_", dir=Path.home()))
    print("RUN_DIR=" + str(result), flush=True)
    return result


def map_read(path):
    return {int(k): v for k, v in json.loads(path.read_text()).items()}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("API redirects forbidden")


class Api:
    def __init__(self, rt):
        self.base = rt.base
        token_env = "KARZAR_CATEGORY_A_ADMIN_TOKEN" if rt.plane == "catalog_staging" else "KARZAR_CATEGORY_B_ADMIN_TOKEN"
        self.token = os.getenv(token_env) or getpass.getpass("Environment-specific super-admin token (hidden): ")
        require(bool(self.token.strip()), "Admin token required")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def change(self, pid, wanted):
        body = json.dumps({"base_price": None if wanted is None else str(wanted)}).encode()
        q = Request(self.base + "/products/" + str(int(pid)), data=body, method="PUT",
                    headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json",
                             "Accept": "application/json"})
        try:
            with self.opener.open(q, timeout=45) as response:
                require(response.status == 200, "Unexpected API status")
                return json.loads(response.read(5_000_000))
        except HTTPError as exc:
            raise RuntimeError(f"PUT id={pid}: HTTP {exc.code}; reconcile, do not retry") from exc


def postcheck(before, after, wanted):
    require(set(before) == set(after), "Snapshot fields changed")
    for field in before.keys() - MUTABLE:
        require(before[field] == after[field], f"Nonprice drift: {field}")
    require(money(after["base_price"]) == money(wanted), "Price mismatch")
    require(datetime.fromisoformat(after["updated_at"]) > datetime.fromisoformat(before["updated_at"]),
            "Timestamp not advanced")
    require((after["last_price_log_id"] or 0) > (before["last_change_log_id"] or 0)
            and after["last_price_log_id"] == after["last_change_log_id"], "Missing/extra price log")


def mutate(rt, api, pid, before, wanted, path):
    require(rt.snapshot([pid])[pid] == before, "Concurrent change before PUT")
    journal(path, {"event": "intent", "id": pid, "before": before, "wanted": None if wanted is None else str(wanted)})
    response = api.change(pid, wanted)
    require(int(response["id"]) == pid and response["sku"] == before["sku"]
            and money(response["base_price"]) == money(wanted), "API response mismatch")
    after = rt.snapshot([pid])[pid]
    postcheck(before, after, wanted)
    log_id = rt.log_after(pid, before, after, wanted)
    journal(path, {"event": "verified", "id": pid, "after": after, "log_id": log_id})
    return after


def full_verify(before, actual, after):
    require(set(before) == set(actual), "Catalog row scope changed")
    require(all(row == after.get(pid, before[pid]) for pid, row in actual.items()),
            "Unexpected catalog or mapping drift")


def ordered_ids(todo, before):
    # First a previously priced row, then an originally unpriced row when present.
    first = next((pid for pid in todo if money(before[pid]["base_price"]) is not None
                  and before[pid]["safe_mapping"]), None)
    if first is None:
        first = next((pid for pid in todo if money(before[pid]["base_price"]) is not None), None)
    second = next((pid for pid in todo if money(before[pid]["base_price"]) is None
                   and not before[pid]["safe_mapping"]), None)
    canaries = [pid for pid in (first, second) if pid is not None]
    return canaries + [pid for pid in todo if pid not in canaries]


def wave(rt, api, identity, before, todo, path, manifest=None):
    after = {}
    for i, pid in enumerate(ordered_ids(todo, before), 1):
        if manifest is not None:
            fresh(manifest)
        after[pid] = mutate(rt, api, pid, before[pid], todo[pid], path)
        print(f"{i}/{len(todo)} VERIFIED {before[pid]['sku']}", flush=True)
        if i <= 2:
            full_verify(before, rt.snapshot(), after)
            require(rt.verify_identity() == identity, "Runtime changed during canary")
            print(f"CANARY_{i}=PASS", flush=True)
    final = rt.snapshot()
    full_verify(before, final, after)
    require(rt.verify_identity() == identity, "Runtime changed during wave")
    return after, final


def git_gate(args):
    require(bool(HEX40.fullmatch(args.reviewed_git_sha or "")), "Reviewed Git SHA required")
    root = Path(command(["git", "-C", str(Path(__file__).parent), "rev-parse", "--show-toplevel"]))
    require(command(["git", "-C", str(root), "rev-parse", "HEAD"]) == args.reviewed_git_sha, "Git SHA mismatch")
    require(not command(["git", "-C", str(root), "status", "--porcelain"]), "Reviewed checkout must be clean")
    rel = str(Path(__file__).resolve().relative_to(root))
    command(["git", "-C", str(root), "ls-files", "--error-unmatch", rel])
    # Refuse private files in checkout, even ignored ones.
    for path in (args.manifest, args.profile, args.rehearsal_report, args.from_run):
        if path is not None:
            require(not path.resolve().is_relative_to(root), "Private inputs must remain outside Git checkout")
    return root


def category_gate(args, plane, rt):
    require(os.environ.get("KARZAR_API_BASE") == rt.base and os.environ.get("KARZAR_DATA_PLANE") == plane,
            "Explicit API base/data-plane required")
    expected = "A" if plane == "catalog_staging" else "B"
    require(os.environ.get("KARZAR_INGESTION_CATEGORY") == expected, "Wrong ingestion category")
    allow = os.environ.get("KARZAR_ALLOW_PRODUCTION_WRITE")
    require((allow == "1") if plane == "live" else (allow in (None, "", "0")), "Wrong production-write opt-in")
    root = git_gate(args)
    sys.path.insert(0, str(root / "scripts"))
    from ingestion_boundary import assert_destination_allowed
    assert_destination_allowed(rt.base, label="KARZAR_API_BASE")


def backup(rt, identity, path):
    root = Path(rt.profile["live_compose_root"])
    script = root / "scripts/backup_db.sh"
    require(script.is_file(), "Canonical backup script missing")
    require(rt.verify_identity() == identity, "Runtime changed before backup")
    command(["bash", str(script)], cwd=root, env={**os.environ, "BACKUP_DIR": str(path)}, timeout=1200)
    files = list(path.glob("karzar_*.sql.gz"))
    require(len(files) == 1 and files[0].stat().st_size > 1024, "Missing database backup")
    files[0].chmod(0o600)
    command(["gzip", "-t", str(files[0])], timeout=1200)
    save(path / "BACKUP.json", {"path": str(files[0]), "sha256": sha(files[0]),
                               "bytes": files[0].stat().st_size})
    print("FULL_DB_BACKUP=PASS", flush=True)


def validate_rehearsal(args, profile):
    require(args.rehearsal_report is not None and args.rehearsal_report.is_file(), "Category A rehearsal required")
    r = read_pinned(args.rehearsal_report, args.rehearsal_sha256)
    require(r.get("status") == "PASS_REHEARSAL" and r.get("category") == "A"
            and r.get("manifest_sha256") == profile["manifest_sha256"]
            and r.get("profile_sha256") == args.profile_sha256
            and r.get("reviewed_git_sha") == args.reviewed_git_sha
            and r.get("apply_verified") == r.get("rollback_verified") == profile["target_count"]
            and r.get("live_writes") == r.get("external_hesabfa_writes") == 0
            and r.get("identity", {}).get("plane") == "catalog_staging"
            and r.get("identity", {}).get("source_hashes") == profile["runtime_source_sha256"],
            "Rehearsal evidence mismatch")


def rollback_plan(args, profile, before, targets):
    require(args.from_run is not None and args.from_run.is_dir(), "Original apply run required")
    meta = json.loads((args.from_run / "RUN_IDENTITY.json").read_text())
    require(meta.get("mode") == "apply" and meta.get("manifest_sha256") == profile["manifest_sha256"]
            and meta.get("profile_sha256") == args.profile_sha256, "Original run identity mismatch")
    original = map_read(args.from_run / "BEFORE_ALL.json")
    events = [json.loads(x) for x in (args.from_run / "apply.jsonl").read_text().splitlines()]
    require(len(events) % 2 == 0 and bool(events), "Uncertain writes: reconcile manually")
    intents = []
    for intent, verified in zip(events[::2], events[1::2], strict=True):
        pid = int(intent["id"])
        require(intent["event"] == "intent" and verified["event"] == "verified"
                and pid == int(verified["id"]) and pid in targets and pid not in intents,
                "Uncertain or duplicate write: reconcile manually")
        require(intent["before"] == original[pid]
                and money(intent["wanted"]) == money(targets[pid]["new_price_toman"]),
                "Original intent does not match approved manifest")
        require(not baseline_diff(targets[pid], original[pid]) and before.get(pid) == verified["after"],
                "Rollback identity drift")
        postcheck(original[pid], verified["after"], intent["wanted"])
        require(verified["log_id"] == verified["after"]["last_change_log_id"], "Original audit ID drift")
        intents.append(pid)
    return {pid: money(original[pid]["base_price"]) for pid in intents}


def require_restored(before, final, targets):
    require(set(before) == set(final), "Rollback row scope mismatch")
    for pid, row in before.items():
        if pid in targets:
            require(money(row["base_price"]) == money(final[pid]["base_price"])
                    and all(row[k] == final[pid][k] for k in row.keys() - MUTABLE), "Restoration mismatch")
        else:
            require(row == final[pid], "Out-of-scope rollback drift")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stage-preflight", "live-preflight", "rehearse", "apply", "rollback"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    parser.add_argument("--reviewed-git-sha")
    parser.add_argument("--ticket")
    parser.add_argument("--approved-by")
    parser.add_argument("--confirm")
    parser.add_argument("--catalog-edits-paused", action="store_true")
    parser.add_argument("--rehearsal-report", type=Path)
    parser.add_argument("--rehearsal-sha256")
    parser.add_argument("--from-run", type=Path)
    args = parser.parse_args()
    p, m, targets = load_inputs(args)
    plane = "catalog_staging" if args.mode in {"stage-preflight", "rehearse"} else "live"
    rt = Runtime(plane, p)
    if args.mode.endswith("preflight"):
        report, _ = preflight(rt, targets)
        report.update(manifest_sha256=p["manifest_sha256"], profile_sha256=args.profile_sha256,
                      source_bound=True, excluded_ids=sorted(EXCLUDED_IDS), production_writes=0)
        d = run_dir()
        save(d / "PREFLIGHT.json", report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        require(report["status"] == "PASS_READONLY", "Preflight HOLD")
        return
    category_gate(args, plane, rt)
    require(args.catalog_edits_paused, "Pause parallel catalog edits before execution")
    if args.mode == "rehearse":
        require(args.confirm == "PDF-PRICE-REHEARSE", "Explicit isolated rehearsal confirmation required")
        report, before = preflight(rt, targets)
        require(report["status"] == "PASS_READONLY", "Isolated baseline HOLD")
        identity = report["identity"]
        d = run_dir()
        save(d / "BEFORE_ALL.json", before)
        api = Api(rt)
        todo = {pid: money(t["new_price_toman"]) for pid, t in targets.items()}
        _, applied = wave(rt, api, identity, before, todo, d / "apply.jsonl")
        _, restored = wave(rt, api, identity, applied,
                           {pid: money(before[pid]["base_price"]) for pid in targets}, d / "rollback.jsonl")
        require_restored(before, restored, targets)
        save(d / "AFTER_ROLLBACK.json", restored)
        evidence = {"status": "PASS_REHEARSAL", "category": "A", "manifest_sha256": p["manifest_sha256"],
                    "profile_sha256": args.profile_sha256, "reviewed_git_sha": args.reviewed_git_sha,
                    "identity": identity, "apply_verified": len(todo), "rollback_verified": len(todo),
                    "live_writes": 0, "external_hesabfa_writes": 0, "ended_utc": utc()}
        save(d / "REHEARSAL.json", evidence)
        print("REHEARSAL=PASS " + str(d / "REHEARSAL.json"), flush=True)
        return
    require(args.confirm == "PDF-PRICE-340" and args.approved_by and args.ticket == TICKET,
            "Explicit owner, ticket and live wave confirmation required")
    validate_rehearsal(args, p)
    # Share the established deploy/maintenance lock; keep it held through the last verification.
    lock_path = Path("/run/karzar-maintenance/operation.lock")
    require(lock_path.is_file(), "Canonical maintenance lock missing")
    with lock_path.open("r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_live(args, rt, p, m, targets)


def run_live(args, rt, profile, manifest, targets):
    identity = rt.verify_identity()
    if args.mode == "apply":
        fresh(manifest)
        report, before = preflight(rt, targets)
        require(report["status"] == "PASS_READONLY" and report["identity"] == identity, "Live baseline HOLD")
        todo = {pid: money(t["new_price_toman"]) for pid, t in targets.items()}
    else:
        before = rt.snapshot()
        todo = rollback_plan(args, profile, before, targets)
    d = run_dir()
    save(d / "RUN_IDENTITY.json", {"mode": args.mode, "manifest_sha256": profile["manifest_sha256"],
                                   "profile_sha256": args.profile_sha256, "reviewed_git_sha": args.reviewed_git_sha,
                                   "ticket": args.ticket, "approved_by": args.approved_by,
                                   "rehearsal_sha256": args.rehearsal_sha256, "runtime": identity, "started_utc": utc()})
    save(d / "BEFORE_ALL.json", before)
    backup(rt, identity, d)
    require(rt.snapshot() == before and rt.verify_identity() == identity, "Drift during backup; no PUT")
    api = Api(rt)
    _, final = wave(rt, api, identity, before, todo, d / (args.mode + ".jsonl"),
                    manifest if args.mode == "apply" else None)
    save(d / "AFTER_ALL.json", final)
    save(d / "SUMMARY.json", {"status": "PASS_DB_EXACT", "mode": args.mode, "verified_updates": len(todo),
                              "nonprice_drift": 0, "out_of_scope_drift": 0, "ended_utc": utc(),
                              "public_verification": "PENDING"})
    print("FINAL_RESULT=PASS_DB_EXACT; PUBLIC_VERIFICATION=PENDING", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("STOP/HOLD: " + str(exc), file=sys.stderr)
        sys.exit(2)
