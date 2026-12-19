#!/usr/bin/env python3
"""Step 37.20 — approved brand metadata only, official API, guarded rollback."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

HERE = Path(__file__).resolve().parent
LOCAL = "http://127.0.0.1:8000/api/v1"
DEPLOY_ROOT = Path("/opt/karzar/Karzar")
MANIFEST_HASH = "2000c87a2bd9715c5219ecf328d67983c1ae6ed48aa3a840b50e596d8f046e3f"
REVISION = "e97733f4431118f5b07e47e393564f53647b6570"
FIELDS = ("meta_title", "meta_description")


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def is_live_base(base):
    # This is an allowlist for an explicitly supplied URL, never a default.
    if not isinstance(base, str):
        return False
    parts = urlsplit(base)
    return (
        parts.geturl() == base
        and (parts.scheme, parts.netloc, parts.path, parts.query, parts.fragment)
        == ("https", "api.karzartools.com", "/api/v1", "", "")
    )


def allowed_base(base):
    return base == LOCAL or is_live_base(base)


def utc():
    return datetime.now(timezone.utc).isoformat()


def command(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout.strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest():
    p = HERE / "manifest.json"
    check(digest(p) == MANIFEST_HASH, "Manifest checksum mismatch")
    m = json.loads(p.read_bytes())
    rows = m["rows"]
    check(m["ticket"] == 252 and m["step"] == "37.20" and len(rows) == 31, "Invalid manifest scope")
    check({r["id"] for r in rows} == {2, 4, 5, 6, 8, 13, 20, 22, 24, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 37, 38, 39, 41, 42, 43, 44, 45, 46, 48, 49, 50}, "Unexpected target IDs")
    check(all(type(r["id"]) is int and r["id"] > 0 and r["name"] and r["slug"] for r in rows), "Invalid identity")
    check(len({r["slug"] for r in rows}) == 31, "Duplicate slug")
    check(all(r["expected_old_meta_title"] == r["expected_old_meta_description"] == "" for r in rows), "Unexpected baseline")
    for field, maxlen in (("proposed_meta_title", 255), ("proposed_meta_description", 500)):
        check(all(isinstance(r[field], str) and 0 < len(r[field]) <= maxlen and r[field].strip() == r[field] for r in rows), "Invalid metadata")
        check(len({r[field] for r in rows}) == 31, "Duplicate metadata")
    return rows


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Api:
    def __init__(self, base):
        check(allowed_base(base), "Unexpected API base")
        self.base = base
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.token = None

    def request(self, path, method="GET", body=None, form=False):
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        data = None
        if body is not None:
            data = (urlencode(body) if form else json.dumps(body, ensure_ascii=False)).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        try:
            with self.opener.open(Request(self.base + path, data=data, method=method, headers=headers), timeout=30) as resp:
                check(resp.status == 200, f"{method} {path}: HTTP {resp.status}")
                raw = resp.read(10_000_001)
                check(len(raw) <= 10_000_000, "API response too large")
                return json.loads(raw)
        except HTTPError as exc:
            raise RuntimeError(f"{method} {path}: HTTP {exc.code}") from None

    def login(self):
        check(sys.stdin.isatty(), "Interactive terminal required for credentials")
        phone = getpass.getpass("Super-admin phone: ")
        password = getpass.getpass("Super-admin password: ")
        self.token = self.request("/auth/login", "POST", {"username": phone, "password": password}, form=True)["access_token"]
        del phone, password
        me = self.request("/auth/me")
        check(me.get("role") == "super_admin" and me.get("is_active") is True, "Requires active super_admin")
        return me["id"]

    def list(self):
        rows = self.request("/brands/")["data"]
        result = {r["id"]: stable(r) for r in rows}
        check(len(result) == len(rows) and all(type(k) is int for k in result), "Bad brand response")
        return result

    def assert_active(self, rows):
        data = self.request("/brands/?storefront_product_counts=true")["data"]
        indexed = {b["id"]: b for b in data}
        check(len(indexed) == len(data), "Duplicate public brand")
        for r in rows:
            b = indexed.get(r["id"])
            check(b is not None and b["slug"] == r["slug"] and b["name"] == r["name"], f"Public identity drift: {r['id']}")
            check(type(b["product_count"]) is int and b["product_count"] > 0, f"No public products: {r['id']}")

    def get(self, slug):
        return stable(self.request("/brands/slug/" + quote(slug, safe="-")))

    def put(self, cid, payload):
        check(payload and set(payload) <= set(FIELDS), "Forbidden payload field")
        return stable(self.request(f"/brands/{cid}", "PUT", payload))


def stable(row):
    # Product counts are computed catalog state, not mutated by a metadata update.
    return {k: v for k, v in row.items() if k != "product_count"}


def validate_baseline(rows, live):
    for r in rows:
        a = live.get(r["id"])
        check(a is not None and a["name"] == r["name"] and a["slug"] == r["slug"], f"Identity drift: {r['id']}")
        check(all(k in a and a[k] in (None, "") for k in FIELDS), f"Metadata already populated: {r['id']}")


def payload(r):
    return {"meta_title": r["proposed_meta_title"], "meta_description": r["proposed_meta_description"]}


def expected_rows(rows, old):
    new = {cid: dict(r) for cid, r in old.items()}
    for r in rows:
        new[r["id"]].update(payload(r))
    return new


def same(actual, expected, label):
    check(actual == expected, label)


def change(api, before, after, fields):
    cid = before["id"]
    check(fields and set(fields) <= set(FIELDS), "Forbidden update")
    same(api.get(before["slug"]), before, f"Pre-write drift: {cid}")
    actual = api.put(cid, fields)
    # Official API response must contain only the intended change.
    same(actual, after, f"PUT response mismatch: {cid}")
    same(api.get(before["slug"]), after, f"Post-write drift: {cid}")


def append(path, record):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": utc(), **record}, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def save(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def git_identity():
    root = Path(command("git", "-C", str(HERE), "rev-parse", "--show-toplevel"))
    check(HERE == root / "scripts" / "seo" / "step37-20", "Mutation runner must be tracked at canonical repository location")
    names = [str((HERE / f).relative_to(root)) for f in ("manifest.json", "run.py")] + ["scripts/ingestion_boundary.py"]
    command("git", "-C", str(root), "diff", "--exit-code", "HEAD", "--", *names)
    command("git", "-C", str(root), "ls-files", "--error-unmatch", *names)
    return command("git", "-C", str(root), "rev-parse", "HEAD")


def live_gate():
    # These are read-only inspections and intentionally never print container env.
    check(os.environ.get("KARZAR_DATA_PLANE") == "live", "Explicit live plane required")
    check(os.environ.get("KARZAR_ALLOW_PRODUCTION_WRITE") == "1" and os.environ.get("KARZAR_INGESTION_CATEGORY") == "B", "Category B opt-in required")
    ident = json.loads(command("docker", "inspect", "lathe_api"))[0]
    env = dict(x.split("=", 1) for x in ident["Config"]["Env"] if "=" in x)
    check(env.get("POSTGRES_DB") == "karzar_staging" and env.get("KARZAR_DATA_PLANE", "live") == "live", "Wrong database plane")
    check(ident["Config"]["Labels"]["com.docker.compose.project.working_dir"] == str(DEPLOY_ROOT), "Unexpected live compose root")
    api_revision = command("docker", "image", "inspect", ident["Image"], "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}')
    check(api_revision == "fbdda16f93ff48631a9ae926609a93f409761241", "Live API changed; review before execution")
    db_identity = command("docker", "exec", "-i", "lathe_postgres", "sh", "-c",
        'psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        input="BEGIN READ ONLY; SELECT current_database() || '|' || (SELECT version_num FROM alembic_version) || '|' || (SELECT system_identifier FROM pg_control_system()); ROLLBACK;")
    check(db_identity == "karzar_staging|rbac02role01|7664189378775347234", "Live DB identity/schema changed")
    image = command("docker", "inspect", "-f", "{{.Image}}", "karzar_shop")
    revision = command("docker", "image", "inspect", image, "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}')
    check(revision == REVISION, "Live storefront changed; review before execution")


def full_backup(run_dir):
    script = DEPLOY_ROOT / "scripts" / "backup_db.sh"
    compose = ("docker", "compose", "-f", str(DEPLOY_ROOT / "docker-compose.yml"))
    db = command("docker", "inspect", "-f", "{{.Id}}", "lathe_postgres")
    check(command(*compose, "ps", "-q", "db") == db, "Canonical backup compose DB mismatch")
    check("lathe_postgres" in command(*compose, "ps", "--status", "running"), "Backup would not use live container")
    output = command("bash", str(script), cwd=DEPLOY_ROOT, env={**os.environ, "BACKUP_DIR": str(run_dir)})
    backups = list(run_dir.glob("karzar_*.sql.gz"))
    check(len(backups) == 1 and backups[0].stat().st_size > 1024, "No valid backup artifact")
    p = backups[0]
    p.chmod(0o600)
    command("gzip", "-t", str(p))
    print("FULL_DB_BACKUP=PASS", str(p), flush=True)
    return str(p)


def live_db_snapshot():
    raw = command("docker", "exec", "-i", "lathe_postgres", "sh", "-c",
        'psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        input="BEGIN READ ONLY; SET LOCAL statement_timeout = '5s'; SELECT jsonb_agg(to_jsonb(b) ORDER BY b.id) FROM brands b; ROLLBACK;")
    rows = json.loads(raw)
    check(isinstance(rows, list) and len({r["id"] for r in rows}) == len(rows), "Invalid DB snapshot")
    return {r["id"]: r for r in rows}

def verify_api_db(api_rows, db_rows):
    check(set(api_rows) == set(db_rows), "API/DB row scope mismatch")
    for cid, row in api_rows.items():
        check(all(row[k] == db_rows[cid][k] for k in ("id", "name", "slug", "country", *FIELDS)), f"API/DB projection drift: {cid}")

def verify_db(actual, expected, previous, targets, phase):
    """Check all columns including the expected server-generated audit timestamp."""
    check(set(actual) == set(expected) == set(previous), f"{phase}: row scope mismatch")
    issues = []
    for cid, row in actual.items():
        wanted = expected[cid]
        prev = previous[cid]
        keys = set(row) | set(wanted)
        diff = sorted(k for k in keys - {"updated_at"} if k not in row or k not in wanted or row[k] != wanted[k])
        if diff:
            issues.append((cid, diff))
        try:
            now = datetime.fromisoformat(row["updated_at"])
            old = datetime.fromisoformat(prev["updated_at"])
            if cid in targets:
                if not now > old:
                    issues.append((cid, ["updated_at_not_advanced"]))
            elif row["updated_at"] != prev["updated_at"]:
                issues.append((cid, ["updated_at_unexpected_change"]))
        except (KeyError, TypeError, ValueError):
            issues.append((cid, ["invalid_updated_at"]))
    if issues:
        print(f"{phase}_DB_DRIFT={json.dumps(issues[:20])}", flush=True)
        raise RuntimeError(f"{phase}: {len(issues)} unexpected DB differences")
    print(f"{phase}_DB_EXACT=PASS rows={len(actual)} audit_timestamp_advanced={len(targets)}", flush=True)


def snapshot_map(raw):
    return {int(k): v for k, v in raw.items()}


def clean_rollback_candidates(rows, old, current, attempted):
    expected = expected_rows(rows, old)
    check(attempted <= {r["id"] for r in rows}, "Unknown attempted id")
    todo = []
    for r in rows:
        cid = r["id"]
        if cid not in attempted:
            continue
        actual = current.get(cid)
        if actual == old[cid]:
            continue
        check(actual == expected[cid], f"Unsafe rollback drift: {cid}")
        todo.append((r, actual, old[cid]))
    return todo


def selftest(rows):
    # In-memory negative tests; no HTTP calls or production access.
    check(allowed_base(LOCAL), "Local allowlist")
    check(is_live_base("https://api.karzartools.com/api/v1"), "Explicit live allowlist")
    for invalid in (None, "", "http://api.karzartools.com/api/v1",
                    "https://api.karzartools.com.evil.example/api/v1",
                    "https://api.karzartools.com@evil.example/api/v1",
                    "https://api.karzartools.com/api/v1?",
                    "https://api.karzartools.com/api/v1#x"):
        check(not allowed_base(invalid), "Invalid API base accepted")
    old = {r["id"]: {"id": r["id"], "name": r["name"], "slug": r["slug"], "meta_title": None, "meta_description": ""} for r in rows}
    old[3] = {"id": 3, "name": "Protected fixture", "slug": "protected-fixture", "meta_title": "Keep title", "meta_description": "Keep description"}
    targets = {r["id"] for r in rows}
    validate_baseline(rows, old)
    new = expected_rows(rows, old)
    check(sum(old[k]["meta_title"] != new[k]["meta_title"] for k in old) == 31, "Title delta")
    check(sum(old[k]["meta_description"] != new[k]["meta_description"] for k in old) == 31, "Description delta")
    check(len(clean_rollback_candidates(rows, old, new, targets)) == 31, "Rollback candidates")
    for field in ("name", "slug", "meta_title", "meta_description"):
        bad = {k: dict(v) for k, v in old.items()}
        bad[rows[0]["id"]][field] = "changed"
        try:
            validate_baseline(rows, bad)
        except RuntimeError:
            pass
        else:
            raise RuntimeError(f"Negative test failed: {field}")
    bad = {k: dict(v) for k, v in new.items()}
    bad[rows[0]["id"]]["meta_title"] = "third party update"
    try:
        clean_rollback_candidates(rows, old, bad, targets)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Unsafe rollback accepted")
    class Fake:
        def __init__(self):
            self.data = {k: dict(v) for k, v in old.items()}
            self.calls = []
        def get(self, slug):
            return dict(next(r for r in self.data.values() if r["slug"] == slug))
        def put(self, cid, data):
            self.calls.append((cid, data))
            self.data[cid].update(data)
            return dict(self.data[cid])
    fake = Fake()
    for r in rows:
        cid = r["id"]
        change(fake, old[cid], new[cid], payload(r))
    same(fake.data, new, "Simulated apply")
    for r, before, after in clean_rollback_candidates(rows, old, fake.data, targets):
        change(fake, before, after, {k: after[k] for k in payload(r)})
    same(fake.data, old, "Simulated rollback")
    check(len(fake.calls) == 62, "Simulated count")
    check(all(cid in targets and set(fields) == set(FIELDS) for cid, fields in fake.calls), "Scope or field leak")
    first = rows[0]["id"]
    partial = {cid: dict(row) for cid, row in old.items()}
    partial[first] = dict(new[first])
    check(len(clean_rollback_candidates(rows, old, partial, {first})) == 1, "Partial rollback scope")
    for bad in ({k: v for k, v in old.items() if k != first},):
        try:
            validate_baseline(rows, bad)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("Missing row accepted")
    # Reject foreign fields before opening HTTP.
    try:
        Api(LOCAL).put(first, {"name": "forbidden"})
    except RuntimeError as exc:
        check("Forbidden payload" in str(exc), "Wrong rejection")
    else:
        raise RuntimeError("Forbidden field accepted")
    check(fake.data[3] == old[3], "Protected fixture changed")
    print("SELFTEST=PASS 31 apply + 31 rollback + drift rejection")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("selftest", "preflight", "apply", "rollback"):
        modes.add_argument("--" + mode, action="store_true")
    parser.add_argument("--approved-by")
    parser.add_argument("--confirm")
    parser.add_argument("--from-run", type=Path)
    args = parser.parse_args()
    rows = manifest()
    if args.selftest:
        selftest(rows)
        return
    base = os.environ.get("KARZAR_API_BASE")
    check(allowed_base(base), "Set explicit KARZAR_API_BASE")
    api = Api(base)
    if args.preflight:
        validate_baseline(rows, api.list())
        if is_live_base(base):
            api.assert_active(rows)
        print("FINAL_RESULT=PASS_READONLY titles=31 descriptions=31")
        return
    check(args.approved_by and args.confirm == "STEP37-20", "Owner approval and confirmation required")
    check((args.from_run is not None) == args.rollback, "--from-run required for rollback only")
    # Apply the repository's canonical Category B guard before any write.
    sha = git_identity()
    sys.path.insert(0, str(HERE.parents[1]))
    from ingestion_boundary import assert_destination_allowed
    assert_destination_allowed(base, label="KARZAR_API_BASE")
    if is_live_base(base):
        live_gate()
    else:
        check(os.environ.get("KARZAR_DATA_PLANE") == "development" and os.environ.get("KARZAR_INGESTION_CATEGORY") == "A" and os.environ.get("KARZAR_ALLOW_PRODUCTION_WRITE") != "1", "Local Category A only")
    # Local private evidence/backup. Production run is performed by the owner on VPS.
    run_dir = Path(tempfile.mkdtemp(prefix="karzar-step37-20-", dir=str(Path.home())))
    journal = run_dir / "journal.jsonl"
    print("RUN_DIR=" + str(run_dir), flush=True)
    append(journal, {"event": "start", "ticket": 252, "sha": sha, "base": base, "approved_by": args.approved_by, "mode": "rollback" if args.rollback else "apply", "manifest_sha256": MANIFEST_HASH})
    try:
        actor = api.login()
        append(journal, {"event": "authenticated", "actor_id": actor})
        before = api.list()
        db_before = live_db_snapshot() if is_live_base(base) else None
        if db_before is not None:
            verify_api_db(before, db_before)
        if args.apply:
            validate_baseline(rows, before)
            if is_live_base(base):
                api.assert_active(rows)
            after = expected_rows(rows, before)
            todo = [(r, before[r["id"]], after[r["id"]]) for r in rows]
        else:
            source = args.from_run.resolve()
            info = json.loads((source / "snapshot.json").read_bytes())
            check(info["manifest_sha256"] == MANIFEST_HASH and info["base"] == base and info["mode"] == "apply", "Wrong source snapshot")
            old = snapshot_map(info["before"])
            validate_baseline(rows, old)
            attempted = {x["id"] for x in map(json.loads, (source / "journal.jsonl").read_text().splitlines()) if x["event"] == "attempt"}
            todo = clean_rollback_candidates(rows, old, before, attempted)
            if db_before is not None:
                source_db = snapshot_map(json.loads((source / "db_before.json").read_bytes()))
                for r, _, _ in todo:
                    cid = r["id"]
                    same({k: v for k, v in db_before[cid].items() if k not in (*FIELDS, "updated_at")},
                         {k: v for k, v in source_db[cid].items() if k not in (*FIELDS, "updated_at")},
                         f"Unsafe raw DB rollback drift: {cid}")
            after = {k: dict(v) for k, v in before.items()}
            for r, _, target in todo:
                after[r["id"]] = target
        if db_before is not None:
            db_expected = {cid: dict(r) for cid, r in db_before.items()}
            for r, _, target in todo:
                cid = r["id"]
                db_expected[cid].update({k: target[k] for k in FIELDS})
            save(run_dir / "db_before.json", db_before)
            save(run_dir / "db_expected.json", db_expected)
        save(run_dir / "snapshot.json", {"manifest_sha256": MANIFEST_HASH, "base": base, "mode": "apply" if args.apply else "rollback", "before": before, "expected": after})
        if is_live_base(base):
            backup = full_backup(run_dir)
            append(journal, {"event": "backup", "path": backup})
        same(api.list(), before, "Brand state changed during backup; stop")
        if db_before is not None:
            same(live_db_snapshot(), db_before, "DB drift during backup; stop")
            if args.apply:
                api.assert_active(rows)
        for r, previous, target in todo:
            cid = r["id"]
            fields = payload(r) if args.apply else {k: target[k] for k in payload(r)}
            append(journal, {"event": "attempt", "id": cid})
            change(api, previous, target, fields)
            append(journal, {"event": "verified", "id": cid})
            print(f"VERIFIED brand={cid}", flush=True)
        same(api.list(), after, "Final catalog brands differ from expected")
        if db_before is not None:
            db_actual = live_db_snapshot()
            save(run_dir / "db_after.json", db_actual)
            verify_db(db_actual, db_expected, db_before, {r["id"] for r, _, _ in todo}, "ROLLBACK" if args.rollback else "APPLY")
            verify_api_db(after, db_actual)
        append(journal, {"event": "complete", "changed": len(todo)})
        print("FINAL_RESULT=PASS_" + ("APPLY" if args.apply else "ROLLBACK"), "changed=" + str(len(todo)))
    except BaseException as exc:
        # Never automatically retry a PUT that may have committed; review journal.
        append(journal, {"event": "stopped", "error_type": type(exc).__name__})
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("FINAL_RESULT=FAIL:", exc, file=sys.stderr)
        sys.exit(1)
