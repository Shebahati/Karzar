#!/usr/bin/env python3
"""Run PR598 validate/apply/rollback SQL ONLY in a disposable isolated PostgreSQL.

No remote PostgreSQL, no production host, no ports, no Docker volumes, no SSH.
A synthetic authorization is created in memory ONLY for this ephemeral database;
it is NOT a production approval or a release artifact.

Usage on an operator workstation (with local Docker and postgres:16-bookworm image):
  python3 scripts/catalog_target/legacy9_pg_isolated.py \
    --products "$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324/02_LEGACY_9_PRODUCTS.csv" \
    --categories "$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324/01_ALL_CATEGORIES.csv" \
    --report /tmp/pr598-isolated-pg-report.json
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from legacy9_migration import audit, load_owner_release, render_sql, GateError, EXPECTED_DB
from legacy9_rollback import render_rollback_sql

POSTGRES_IMAGE = "postgres:16-bookworm"
ALLOWED_POSTGRES_IMAGES = {
    "postgres:16-bookworm",
    "postgres:16-alpine",
}
DB = "karzar_legacy9_sandbox"
DB_USER = "legacy9_sandbox"


def call(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(args, text=True, capture_output=True, check=False, timeout=150)
    if check and result.returncode:
        raise RuntimeError(
            f"command_failed={args[:3]} rc={result.returncode} "
            f"stdout={result.stdout[-1500:]} stderr={result.stderr[-2000:]}"
        )
    return result


def assert_local_docker(image: str = POSTGRES_IMAGE) -> None:
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise GateError("remote_or_overridden_docker_context_forbidden")
    host = socket.gethostname()
    if host == "srv5944957438" or "karzar-vps" in host:
        raise GateError("production_host_forbidden")
    endpoint = call(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]).stdout.strip()
    if not endpoint.startswith("unix:///"):
        raise GateError("non_local_docker_socket_forbidden:" + endpoint)
    daemon = call(["docker", "info", "--format", "{{.Name}}"]).stdout.strip()
    if daemon == "srv5944957438" or "karzar-vps" in daemon:
        raise GateError("production_docker_daemon_forbidden")
    call(["docker", "image", "inspect", image])


def build_csv(rows: list[dict[str, str]], columns: list[str]) -> str:
    target = io.StringIO()
    writer = csv.writer(target, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(row[c] for c in columns)
    return target.getvalue()


def create_release(a) -> dict:
    moves = [p for p in a.plan if p["decision"] in {"MOVE_EXISTING_REVIEW", "MOVE_NEW_REVIEW"}]
    used_codes = {p["new_category_code"] for p in moves if p["new_category_code"]}
    cats = [
        {
            "code": p["code"],
            "name_fa": p["name_fa"],
            "parent_id": int(p["parent_existing_id"]),
            "slug": p.get("slug") or "pr598-isolated-" + p["code"].lower().replace("_", "-"),
        }
        for p in a.proposals if p["code"] in used_codes
    ]
    return {
        "issue": 354, "pr": 598, "database": EXPECTED_DB,
        "plan_sha256": a.plan_sha256,
        "products_sha256": a.products_sha256,
        "categories_sha256": a.categories_sha256,
        "approval_status": "OWNER_APPROVED",
        "approval_reference": "KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION",
        "authorize_production_apply": False,
        "approved_move_count": len(moves),
        "approved_product_ids": [int(p["product_id"]) for p in moves],
        "approved_new_categories": cats,
        "approve_policy_overrides": False,
    }


def execute_psql(container: str, command: str, *, check=True) -> subprocess.CompletedProcess:
    return call(
        ["docker", "exec", container, "psql", "-X", "-v", "ON_ERROR_STOP=1",
         "-U", DB_USER, "-d", DB, "-c", command], check=check
    )


def execute_file(container: str, source: Path, target: str, *, check=True) -> subprocess.CompletedProcess:
    call(["docker", "cp", str(source), container + ":" + target])
    return call(
        ["docker", "exec", container, "psql", "-X", "-v", "ON_ERROR_STOP=1",
         "-U", DB_USER, "-d", DB, "-f", target], check=check
    )


def scalar(container: str, sql: str) -> int:
    p = call(["docker", "exec", container, "psql", "-X", "-A", "-t", "-v",
              "ON_ERROR_STOP=1", "-U", DB_USER, "-d", DB, "-c", sql])
    return int(p.stdout.strip())


def check_assignments(container: str, original: dict[str, str]) -> None:
    p = call(["docker", "exec", container, "psql", "-X", "-A", "-t", "-F", ",",
              "-U", DB_USER, "-d", DB, "-c", "SELECT id,category_id FROM products ORDER BY id"])
    actual = dict(csv.reader(io.StringIO(p.stdout)))
    if actual != original:
        raise AssertionError(
            f"category_assignment_mismatch expected={len(original)} observed={len(actual)} "
            f"changed={sum(original.get(k) != v for k, v in actual.items())}"
        )


def run(products: Path, categories: Path, report: Path, image: str,
        review_ledger: Path | None = None, *, audit_override=None) -> dict:
    if image not in ALLOWED_POSTGRES_IMAGES:
        raise GateError("unapproved_postgres_image")
    assert_local_docker(image)
    root = Path(__file__).resolve().parents[2] / "audit/taxonomy-legacy9-20261114"
    if audit_override is not None:
        if review_ledger is not None:
            raise GateError("rebased_and_historical_review_must_not_mix")
        a = audit_override
        expected_product_count = 1365
        expected_move = 542
        expected_new_categories = 17
        expected_protected = 823
        if len(a.plan) != expected_product_count or len(a.products) != expected_product_count:
            raise GateError("invalid_rebased_1365_cohort")
        if sum(row["decision"] in {"MOVE_EXISTING_REVIEW", "MOVE_NEW_REVIEW"}
               for row in a.plan) != expected_move:
            raise GateError("invalid_rebased_542_move_cohort")
    else:
        a = audit(products, categories, root / "locked_sku_decisions_1385.csv",
                  root / "sku_evidence_1385.csv", root / "category_proposals_v2.csv")
        if review_ledger is not None:
            from legacy9_step9_overlay import review_overlay
            a = review_overlay(a, review_ledger)
        expected_product_count = 1385
        expected_move = 550 if review_ledger is not None else 377
        expected_new_categories = 17 if review_ledger is not None else 6
        expected_protected = 835 if review_ledger is not None else 1385 - expected_move
        if len(a.plan) != expected_product_count:
            raise GateError("invalid_1385_cohort")
    release = create_release(a)
    with tempfile.TemporaryDirectory(prefix="pr598-isolated-test-") as tmp:
        td = Path(tmp)
        owner = td / "synthetic_not_owner_approval.json"
        owner.write_text(json.dumps(release, ensure_ascii=False), encoding="utf8")
        moves, new_cats, approved = load_owner_release(a, owner, require_commit=False)
        if len(moves) != expected_move or len(new_cats) != expected_new_categories:
            raise GateError("unexpected_test_cohort")
        validate = td / "validate_only.sql"
        apply = td / "isolated_apply.sql"
        rollback = td / "isolated_rollback.sql"
        validate.write_text(render_sql(a, moves, new_cats, approved, commit=False, sandbox_test_database=DB), encoding="utf8")
        apply.write_text(render_sql(a, moves, new_cats, approved, commit=True, sandbox_test_database=DB), encoding="utf8")
        rb_approval = {**approved, "authorize_production_rollback": True,
                       "rollback_approval_reference": "KARZAR-LEGACY9-ROLLBACK-ISOLATED-TEST"}
        rollback.write_text(render_rollback_sql(a, moves, new_cats, rb_approval, sandbox_test_database=DB), encoding="utf8")

        category_rows = a.categories
        product_rows = a.products
        (td / "categories.csv").write_text(
            build_csv(category_rows, ["category_id", "category_name", "slug", "parent_id"]), encoding="utf8")
        (td / "products.csv").write_text(
            build_csv(product_rows, ["product_id", "sku", "product_name", "current_category_id", "is_active"]),
            encoding="utf8")
        seed_sql = """
CREATE TABLE categories (
  id serial PRIMARY KEY, name varchar(100) NOT NULL, slug varchar(200) UNIQUE NOT NULL,
  parent_id integer, megamenu_hidden boolean NOT NULL DEFAULT false,
  megamenu_as_leaf boolean NOT NULL DEFAULT false,
  UNIQUE(parent_id,name)
);
CREATE TABLE products (
  id integer PRIMARY KEY, sku varchar(50) NOT NULL,
  name varchar(255) NOT NULL, category_id integer NOT NULL REFERENCES categories(id),
  is_active boolean NOT NULL, deleted_at timestamptz,
  base_price numeric(15,2), is_available boolean DEFAULT true,
  updated_at timestamptz NOT NULL DEFAULT NOW()
);
-- Reproduce the real Production BEFORE UPDATE trigger; this caught
-- a release-only problem absent in the earlier synthetic PG16 fixture.
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS trigger AS $pr598$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$pr598$ LANGUAGE plpgsql;
CREATE TRIGGER trg_products_updated_at
BEFORE UPDATE ON products FOR EACH ROW
EXECUTE FUNCTION set_updated_at();
CREATE TABLE product_change_logs (
  id serial PRIMARY KEY, product_id integer NOT NULL REFERENCES products(id),
  field_name varchar(32), old_value text, new_value text, reason varchar(255),
  actor_user_id integer
);
"""
        (td / "schema.sql").write_text(seed_sql, encoding="utf8")
        original = {p["product_id"]: p["current_category_id"] for p in a.products}
        container = "karzar-pr598-sandbox-" + uuid4().hex[:12]
        # NEVER attach ports, named volumes, or any production networks.
        call(["docker", "run", "-d", "--name", container, "--network", "none",
              "--tmpfs", "/var/lib/postgresql/data:rw,size=512m",
              "-e", "POSTGRES_USER=" + DB_USER,
              "-e", "POSTGRES_PASSWORD=isolated-test-only",
              "-e", "POSTGRES_DB=" + DB, image])
        stages = []
        try:
            # Wait for the FINAL server, not the temporary initdb server.
            for _ in range(120):
                pid1 = call(
                    ["docker", "exec", container, "sh", "-c",
                     "cat /proc/1/comm"],
                    check=False,
                )
                if pid1.returncode != 0 or pid1.stdout.strip() != "postgres":
                    time.sleep(0.5)
                    continue

                ready = call(
                    ["docker", "exec", container, "pg_isready",
                     "-U", DB_USER, "-d", DB],
                    check=False,
                )
                if ready.returncode != 0:
                    time.sleep(0.5)
                    continue

                probe = call(
                    ["docker", "exec", container, "psql",
                     "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1",
                     "-U", DB_USER, "-d", DB,
                     "-c", "SELECT current_database()"],
                    check=False,
                )
                if probe.returncode == 0 and probe.stdout.strip() == DB:
                    break

                time.sleep(0.5)
            else:
                raise RuntimeError("isolated_postgres_final_server_not_ready")
            execute_file(container, td / "schema.sql", "/tmp/schema.sql")
            for name in ("categories", "products"):
                call(["docker", "cp", str(td / (name + ".csv")),
                      container + ":/tmp/" + name + ".csv"])
            execute_psql(container, r"\copy categories(id,name,slug,parent_id) FROM '/tmp/categories.csv' WITH (FORMAT csv, HEADER true)")
            execute_psql(container, "SELECT setval(pg_get_serial_sequence('categories','id'),(SELECT MAX(id) FROM categories))")
            execute_psql(container, r"\copy products(id,sku,name,category_id,is_active) FROM '/tmp/products.csv' WITH (FORMAT csv, HEADER true)")
            assert scalar(container, "SELECT COUNT(*) FROM products") == expected_product_count
            assert scalar(container, "SELECT COUNT(*) FROM categories") == 135
            check_assignments(container, original)
            stages.append(f"SANDBOX_SEEDED_{expected_product_count}_135")

            result = execute_file(container, validate, "/tmp/validate.sql")
            if "LEGACY9_TRANSACTION_GATES_PASS" not in result.stderr:
                raise AssertionError("validate_missing_success_marker")
            check_assignments(container, original)
            assert scalar(container, "SELECT COUNT(*) FROM categories") == 135
            assert scalar(container, "SELECT COUNT(*) FROM product_change_logs") == 0
            stages.append("VALIDATE_ONLY_ROLLBACK_PASS")
            # A buggy trigger changing a business column MUST fail-closed.
            # Only category_id + automatic updated_at may change.
            execute_psql(container, """
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $pr598$
BEGIN
 NEW.updated_at = NOW();
 NEW.base_price = COALESCE(NEW.base_price, 0) + 1;
 RETURN NEW;
END; $pr598$ LANGUAGE plpgsql
""")
            blocked = execute_file(container, validate, "/tmp/validate.sql", check=False)
            if blocked.returncode == 0 or "LEGACY9 protected columns changed" not in blocked.stderr:
                raise AssertionError("unrelated_column_trigger_did_not_fail_closed")
            assert scalar(container, "SELECT COUNT(*) FROM categories") == 135
            assert scalar(container, "SELECT COUNT(*) FROM product_change_logs") == 0
            execute_psql(container, """
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $pr598$
BEGIN
 NEW.updated_at = NOW();
 RETURN NEW;
END; $pr598$ LANGUAGE plpgsql
""")
            stages.append("UPDATED_AT_ONLY_ALLOWED_OTHER_COLUMNS_BLOCKED")

            sample = moves[0]
            pid = int(sample["product_id"])
            execute_psql(container, f"UPDATE products SET name=name||' MODIFIED' WHERE id={pid}")
            negative = execute_file(container, validate, "/tmp/validate.sql", check=False)
            if negative.returncode == 0 or "LEGACY9 product identity mismatch" not in negative.stderr:
                raise AssertionError("stale_title_did_not_fail_closed")
            # Safe restoration through SQL string literal from the frozen source, never guessed trimming.
            from legacy9_migration import sqlstr
            execute_psql(container, f"UPDATE products SET name={sqlstr(a.products_by_id[str(pid)]['product_name'])} WHERE id={pid}")
            stages.append("NAME_HASH_DRIFT_BLOCKED")

            execute_file(container, apply, "/tmp/isolated_apply.sql")
            assert scalar(container, "SELECT COUNT(*) FROM product_change_logs") == expected_move
            assert scalar(container, "SELECT COUNT(*) FROM categories") == 135 + expected_new_categories
            assert scalar(container, "SELECT COUNT(*) FROM products") == expected_product_count
            if review_ledger is not None or audit_override is not None:
                approved_ids = {row["product_id"] for row in moves}
                current = call(["docker", "exec", container, "psql", "-X", "-A", "-t", "-F", ",",
                                "-U", DB_USER, "-d", DB, "-c", "SELECT id,category_id FROM products ORDER BY id"])
                current_map = dict(csv.reader(io.StringIO(current.stdout)))
                protected = {pid for pid in original if pid not in approved_ids}
                if len(protected) != expected_protected or any(current_map[pid] != original[pid] for pid in protected):
                    raise AssertionError(f"protected_{expected_protected}_assignments_changed")
                stages.append(f"PROTECTED_{expected_protected}_UNCHANGED_PASS")
            stages.append(f"ISOLATED_APPLY_PASS_{expected_move}")

            execute_file(container, rollback, "/tmp/isolated_rollback.sql")
            assert scalar(container, "SELECT COUNT(*) FROM product_change_logs") == expected_move * 2
            assert scalar(container, "SELECT COUNT(*) FROM categories") == 135 + expected_new_categories
            check_assignments(container, original)
            stages.append(f"ISOLATED_ROLLBACK_PASS_{expected_move}")

            again = execute_file(container, rollback, "/tmp/isolated_rollback.sql", check=False)
            if again.returncode == 0:
                raise AssertionError("second_rollback_should_be_blocked")
            stages.append("REPLAY_ROLLBACK_BLOCKED")

        finally:
            logs = call(["docker", "logs", container], check=False)
            try:
                report.parent.mkdir(parents=True, exist_ok=True)
                Path(str(report) + ".docker.log").write_text(
                    logs.stdout + logs.stderr,
                    encoding="utf-8",
                )
            finally:
                call(["docker", "rm", "-f", container], check=False)
    output = {
        "status": "PASS", "mode": "ISOLATED_NETWORK_NONE_DISPOSABLE_POSTGRES_16",
        "original_snapshot_not_live": True, "temporary_owner_approval_not_valid_for_production": True,
        "products": expected_product_count, "category_baseline": 135, "moved": expected_move,
        "new_categories_test_only": expected_new_categories, "stages": stages,
        "review_ledger_used": review_ledger is not None,
        "rebased_review_used": audit_override is not None, "production_access": False,
        "production_write": False,
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return output


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--products", type=Path, required=True)
    p.add_argument("--categories", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--image", default=POSTGRES_IMAGE)
    p.add_argument("--review-ledger", type=Path, help="Review-only 550/835 overlay; never authorizes Production")
    args = p.parse_args()
    try:
        result = run(args.products, args.categories, args.report, args.image, args.review_ledger)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (RuntimeError, ValueError, OSError, AssertionError, GateError, subprocess.TimeoutExpired) as exc:
        print("LEGACY9_ISOLATED_PG_BLOCKED:", str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
