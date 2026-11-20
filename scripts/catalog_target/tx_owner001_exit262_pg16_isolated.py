#!/usr/bin/env python3
"""Isolated Postgres16 regression for TX-OWNER-001 exit262 SQL, never Production.

Local Docker unix socket only; --network none; no host ports or named volumes.
The PRODUCTION-target SQL is rendered then ONLY the database name is substituted
for the fixed disposable sandbox database, in memory; test SQL is never shipped.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

import legacy9_pg_isolated as iso
import tx_owner001_exit262_prepare as prep

DB = "karzar_legacy9_sandbox"
USER = "legacy9_sandbox"
IMAGE = "postgres:16-alpine"


def gate(ok: bool, label: str) -> None:
    if not ok:
        raise prep.GateError("EXIT262_PG16_" + label)


def query(container: str, statement: str, *, check: bool = True):
    return iso.call(["docker", "exec", container, "psql", "-X", "-A", "-t",
                     "-v", "ON_ERROR_STOP=1", "-U", USER, "-d", DB,
                     "-c", statement], check=check)


def file_sql(container: str, path: Path):
    iso.call(["docker", "cp", str(path), container + ":/tmp/" + path.name])
    return iso.call(["docker", "exec", container, "psql", "-X",
                     "-v", "ON_ERROR_STOP=1", "-U", USER,
                     "-d", DB, "-f", "/tmp/" + path.name], check=False)


def count(container: str, clause: str) -> int:
    return int(query(container, "SELECT count(*) FROM " + clause).stdout.strip())


def run(plan: Path, products: Path, output: Path) -> dict:
    gate(not output.exists(), "OUTPUT_EXISTS")
    iso.assert_local_docker(IMAGE)
    scope = prep.cohort(plan)
    with products.open(encoding="utf-8-sig", newline="") as f:
        read = list(csv.DictReader(f))
    names = {r["product_id"]: r for r in read}
    gate(len(read) == 1365, "PRODUCT_SNAPSHOT_BAD")
    for row in scope:
        current = names.get(row["product_id"])
        gate(current is not None and current["sku"] == row["sku"]
             and current["current_category_id"] == row["source_category_id"]
             and hashlib.sha256(current["product_name"].encode("utf-8")).hexdigest()
                == row["name_sha256"],
             "NAME_SKU_CATEGORY_DRIFT")

    with tempfile.TemporaryDirectory(prefix="tx-owner001-exit262-pg16-") as folder:
        root = Path(folder)
        schema = root / "schema.sql"
        schema.write_text("""
CREATE TABLE products(
 id integer PRIMARY KEY, sku text NOT NULL, name text NOT NULL,
 category_id integer NOT NULL, is_active boolean NOT NULL,
 is_available boolean NOT NULL, deleted_at timestamptz,
 updated_at timestamptz NOT NULL DEFAULT NOW(),
 base_price numeric(15,2) DEFAULT 10
);
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS trigger AS $txfixture$
BEGIN NEW.updated_at=NOW(); RETURN NEW; END;
$txfixture$ LANGUAGE plpgsql;
CREATE TRIGGER trg_products_updated_at BEFORE UPDATE ON products
FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TABLE product_change_logs(
 id serial PRIMARY KEY, product_id integer, field_name text,
 old_value text, new_value text, reason text, actor_user_id integer
);
""", encoding="utf-8")

        csvpath = root / "seed.csv"
        with csvpath.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "sku", "name", "category_id",
                             "is_active", "is_available"])
            for i, r in enumerate(scope):
                writer.writerow([r["product_id"], r["sku"],
                                 names[r["product_id"]]["product_name"],
                                 r["source_category_id"], "true",
                                 "true" if i < 167 else "false"])

        sql = prep.prepare_apply(scope)
        needle = "current_database() <> 'karzar_staging'"
        gate(sql.count(needle) == 1, "DB_GATE_NEEDS_ONE_REPLACEMENT")
        sql = sql.replace(needle, "current_database() <> 'karzar_legacy9_sandbox'")
        gate(sql.rstrip().endswith("COMMIT;"), "SQL_NOT_COMMIT")
        apply_file = root / "sandbox_apply.sql"
        apply_file.write_text(sql, encoding="utf-8")
        post_file = root / "sandbox_postcheck.sql"
        post_file.write_text(prep.prepare_postcheck(scope), encoding="utf-8")

        container = "tx-owner001-exit262-" + uuid4().hex[:12]
        iso.call(["docker", "run", "-d", "--name", container,
                  "--network", "none",
                  "--tmpfs", "/var/lib/postgresql/data:rw,size=512m",
                  "-e", "POSTGRES_USER=" + USER,
                  "-e", "POSTGRES_PASSWORD=local-test-only",
                  "-e", "POSTGRES_DB=" + DB, IMAGE])
        try:
            for _ in range(120):
                pid = iso.call(["docker", "exec", container, "sh", "-c",
                                "cat /proc/1/comm"], check=False)
                ready = iso.call(["docker", "exec", container, "pg_isready",
                                  "-U", USER, "-d", DB], check=False)
                probe = query(container, "SELECT current_database()", check=False)
                if (pid.returncode == 0 and pid.stdout.strip() == "postgres"
                    and ready.returncode == 0
                    and probe.returncode == 0 and probe.stdout.strip() == DB):
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("PG16 sandbox not ready")

            gate(file_sql(container, schema).returncode == 0, "SCHEMA_SEED_FAILED")
            iso.call(["docker", "cp", str(csvpath), container + ":/tmp/seed.csv"])
            query(container, r"\copy products(id,sku,name,category_id,is_active,is_available) "
                  r"FROM '/tmp/seed.csv' WITH (FORMAT csv, HEADER true)")
            gate(count(container, "products") == 262, "SEED_COUNT_WRONG")

            # First deliberately change base_price in a BEFORE UPDATE trigger.
            # This must abort the entire SQL, and preserve all original records.
            query(container, """
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $test$
BEGIN NEW.updated_at=NOW(); NEW.base_price=20; RETURN NEW; END;
$test$ LANGUAGE plpgsql
""")
            failed = file_sql(container, apply_file)
            gate(failed.returncode != 0 and
                 "unrelated product fields changed" in failed.stderr,
                 "TRIGGER_NEGATIVE_TEST_DID_NOT_FAIL")
            gate(count(container, "products WHERE deleted_at IS NULL") == 262
                 and count(container, "product_change_logs") == 0,
                 "TRIGGER_NEGATIVE_TEST_DID_NOT_ROLLBACK")

            query(container, """
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $test$
BEGIN NEW.updated_at=NOW(); RETURN NEW; END;
$test$ LANGUAGE plpgsql
""")
            applied = file_sql(container, apply_file)
            gate(applied.returncode == 0 and
                 "TX_OWNER001_EXIT262_TRANSACTION_GATES_PASS" in applied.stderr,
                 "POSITIVE_APPLY_DID_NOT_COMMIT")

            gate(count(container,
                       "products WHERE deleted_at IS NOT NULL AND "
                       "is_active IS FALSE AND is_available IS FALSE") == 262,
                 "SOFT_DELETE_STATUS_WRONG")
            gate(count(container, "products WHERE base_price<>10") == 0,
                 "PRICE_CHANGED")
            gate(count(container, "product_change_logs") == 262,
                 "AUDIT_COUNT_WRONG")
            post = file_sql(container, post_file)
            gate(post.returncode == 0, "POSTCHECK_FAILED")
            data = [json.loads(line) for line in post.stdout.splitlines()
                    if line.lstrip().startswith("{")]
            gate(len(data) == 1, "POSTCHECK_NOT_ONE_JSON")
            state = data[0]
            gate(all(state.get(k) == v for k, v in {
                "database": DB, "read_only": "on", "expected": 262,
                "identities_match": 262,
                "soft_deleted_inactive_unavailable": 262,
                "live_category_158": 0, "live_category_160": 0,
                "catalog_exit_audit_logs": 262,
                "audit_previously_available": 167,
            }.items()), "POSTCHECK_MISMATCH")
        finally:
            iso.call(["docker", "rm", "-f", container], check=False)

    report = {"status": "PASS", "rows": 262,
              "previously_available": 167,
              "negative_trigger_unauthorized_price_change": "BLOCKED_ROLLED_BACK",
              "positive_soft_delete": "PASS",
              "postcheck": "PASS",
              "mode": "LOCAL_ISOLATED_PG16_NETWORK_NONE",
              "production_access": False, "production_write": False}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--products", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    try:
        print(json.dumps(run(args.plan, args.products, args.report), indent=2))
        print("TX_OWNER001_EXIT262_ISOLATED_PG16=PASS")
        return 0
    except (OSError, ValueError, RuntimeError, AssertionError, prep.GateError) as exc:
        print("TX_OWNER001_EXIT262_ISOLATED_PG16_BLOCKED: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
