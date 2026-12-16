#!/usr/bin/env python3
"""Step 37.16 — approved category metadata only, official API, guarded rollback."""
import argparse
import getpass
import gzip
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
MANIFEST_HASH = "d5247f41bd99c572be1159bee583879eb5d4d4241850539836a4c5b48e0dde72"
REVISION = "580364d296d53d642b25abb7a20e5bba1a3054b6"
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
    check(m["ticket"] == 252 and len(rows) == 39 and len({r["id"] for r in rows}) == 39, "Invalid manifest scope")
    check(all(type(r["id"]) is int and r["id"] > 0 and r["name"] and r["slug"] for r in rows), "Invalid identity")
    check(len({r["slug"] for r in rows}) == 39, "Duplicate slug")
    check(len({r["proposed_meta_title"] for r in rows}) == 39, "Duplicate title")
    check(all(r["expected_old_meta_title"] == r["expected_old_meta_description"] == "" for r in rows), "Unexpected baseline")
    check(all(0 < len(r["proposed_meta_title"]) <= 255 for r in rows), "Invalid title length")
    check(sum(r["description_action"] == "PROPOSE_NEW" for r in rows) == 27, "Wrong description scope")
    check(sum(r["description_action"] == "KEEP_EXISTING_SSR_INTRO_FALLBACK" for r in rows) == 12, "Wrong intro scope")
    check(all((0 < len(r["proposed_meta_description"]) <= 500) if r["description_action"] == "PROPOSE_NEW" else not r["proposed_meta_description"] for r in rows), "Invalid description")
    check(len({r["proposed_meta_description"] for r in rows if r["proposed_meta_description"]}) == 27, "Duplicate description")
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
        rows = self.request("/categories/")["data"]
        result = {r["id"]: stable(r) for r in rows}
        check(len(result) == len(rows) and all(type(k) is int for k in result), "Bad category response")
        return result

    def get(self, slug):
        return stable(self.request("/categories/slug/" + quote(slug, safe="-")))

    def put(self, cid, payload):
        check(payload and set(payload) <= set(FIELDS), "Forbidden payload field")
        return stable(self.request(f"/categories/{cid}", "PUT", payload))


def stable(row):
    # Product counts are computed catalog state, not mutated by a metadata update.
    return {k: v for k, v in row.items() if k != "product_count"}


def validate_baseline(rows, live):
    for r in rows:
        a = live.get(r["id"])
        check(a is not None and a["name"] == r["name"] and a["slug"] == r["slug"], f"Identity drift: {r['id']}")
        check(all(k in a and a[k] in (None, "") for k in FIELDS), f"Metadata already populated: {r['id']}")


def payload(r):
    p = {"meta_title": r["proposed_meta_title"]}
    if r["description_action"] == "PROPOSE_NEW":
        p["meta_description"] = r["proposed_meta_description"]
    return p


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
    # Returned accounting metadata is visible to an authenticated super_admin.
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
    names = [str((HERE / f).relative_to(root)) for f in ("manifest.json", "run.py")]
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
    validate_baseline(rows, old)
    new = expected_rows(rows, old)
    check(sum(old[k]["meta_title"] != new[k]["meta_title"] for k in old) == 39, "Title delta")
    check(sum(old[k]["meta_description"] != new[k]["meta_description"] for k in old) == 27, "Description delta")
    check(len(clean_rollback_candidates(rows, old, new, set(old))) == 39, "Rollback candidates")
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
        clean_rollback_candidates(rows, old, bad, set(old))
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
    for r, before, after in clean_rollback_candidates(rows, old, fake.data, set(old)):
        change(fake, before, after, {k: after[k] for k in payload(r)})
    same(fake.data, old, "Simulated rollback")
    check(len(fake.calls) == 78, "Simulated count")
    print("SELFTEST=PASS 39 apply + 39 rollback + drift rejection")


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
        print("FINAL_RESULT=PASS_READONLY titles=39 descriptions=27 retain=12")
        return
    check(args.approved_by and args.confirm == "STEP37-16", "Owner approval and confirmation required")
    check((args.from_run is not None) == args.rollback, "--from-run required for rollback only")
    # Apply the repository's canonical Category B guard before any write.
    sys.path.insert(0, str(HERE.parents[1]))
    from ingestion_boundary import assert_destination_allowed
    assert_destination_allowed(base, label="KARZAR_API_BASE")
    sha = git_identity()
    if is_live_base(base):
        live_gate()
    else:
        check(os.environ.get("KARZAR_DATA_PLANE") == "development" and os.environ.get("KARZAR_INGESTION_CATEGORY") == "A" and os.environ.get("KARZAR_ALLOW_PRODUCTION_WRITE") != "1", "Local Category A only")
    # Local private evidence/backup. Production run is performed by the owner on VPS.
    run_dir = Path(tempfile.mkdtemp(prefix="karzar-step37-16-", dir=str(Path.home())))
    journal = run_dir / "journal.jsonl"
    print("RUN_DIR=" + str(run_dir), flush=True)
    append(journal, {"event": "start", "ticket": 252, "sha": sha, "base": base, "approved_by": args.approved_by, "mode": "rollback" if args.rollback else "apply", "manifest_sha256": MANIFEST_HASH})
    try:
        actor = api.login()
        append(journal, {"event": "authenticated", "actor_id": actor})
        before = api.list()
        if args.apply:
            validate_baseline(rows, before)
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
            after = {k: dict(v) for k, v in before.items()}
            for r, _, target in todo:
                after[r["id"]] = target
        save(run_dir / "snapshot.json", {"manifest_sha256": MANIFEST_HASH, "base": base, "mode": "apply" if args.apply else "rollback", "before": before, "expected": after})
        if is_live_base(base):
            backup = full_backup(run_dir)
            append(journal, {"event": "backup", "path": backup})
        same(api.list(), before, "Category state changed during backup; stop")
        for r, previous, target in todo:
            cid = r["id"]
            fields = payload(r) if args.apply else {k: target[k] for k in payload(r)}
            append(journal, {"event": "attempt", "id": cid})
            change(api, previous, target, fields)
            append(journal, {"event": "verified", "id": cid})
            print(f"VERIFIED category={cid}", flush=True)
        same(api.list(), after, "Final catalog categories differ from expected")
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
