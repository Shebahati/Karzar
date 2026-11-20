#!/usr/bin/env python3
"""Prepare, NEVER execute, a locked exact-262 TX-OWNER-001 catalog-exit release.

Owner decision: 2026-11-19, cat 158 (196 products) and cat 160 (66 products).
The 1365-row PR598 plan is SHA256-pinned. No DB, Docker, network, Git or
Production access. The SQL uses SERIALIZABLE, a fixed target DB, exact identity,
whole-category counts, a trigger-aware protected-column check and audit logs.
The only proposed product changes are deleted_at, is_active and is_available
(+ updated_at automatically maintained by the existing database trigger).
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

SOURCE_SHA256 = "e068dcc6bcb372e43a442c32c51a8d6aff51a7193ec03d7e114745b0b703211c"
DB = "karzar_staging"
SYSTEM_ID = "7664189378775347234"
REASON = "TX-OWNER-001 catalog_exit 262 cat158-160 2026-11-19"
TABLES = {158: 196, 160: 66}
EXPECTED_AVAILABLE = 167


class GateError(Exception):
    pass


def gate(ok: bool, label: str) -> None:
    if not ok:
        raise GateError("EXIT262_" + label)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quote(s: object) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def cohort(path: Path) -> list[dict[str, str]]:
    gate(path.is_file() and sha(path) == SOURCE_SHA256, "PLAN_SHA_MISMATCH")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    gate(len(rows) == 1365, "PLAN_ROWCOUNT")
    chosen = [r for r in rows if r["source_category_id"] in {"158", "160"}]
    gate(Counter(int(r["source_category_id"]) for r in chosen) == TABLES,
         "CATEGORY_COHORT_MISMATCH")
    gate(len(chosen) == 262
         and len({r["product_id"] for r in chosen}) == 262
         and all(r["decision"] == "HOLD_POLICY" for r in chosen),
         "POLICY_SCOPE_MISMATCH")
    gate(len({r["sku"] for r in chosen}) == 262, "DUPLICATE_SKU")
    gate(all(len(r["name_sha256"]) == 64
             and all(c in "0123456789abcdef" for c in r["name_sha256"])
             for r in chosen), "INVALID_NAME_SHA")
    return sorted(chosen, key=lambda r: int(r["product_id"]))


def expected_values(rows: list[dict[str, str]]) -> str:
    return ",\n".join("(" + ",".join((
        str(int(r["product_id"])),
        quote(r["sku"]),
        str(int(r["source_category_id"])),
        quote(r["name_sha256"]),
    )) + ")" for r in rows)


def sql_header(rows: list[dict[str, str]]) -> str:
    return ("CREATE TEMP TABLE kz_exit_expected "
            "(id integer PRIMARY KEY,sku text NOT NULL,category_id integer NOT NULL,"
            "name_sha text NOT NULL) ON COMMIT DROP;\n"
            "INSERT INTO kz_exit_expected VALUES\n"
            + expected_values(rows) + ";\n")


def prepare_apply(rows: list[dict[str, str]]) -> str:
    first = """-- TX-OWNER-001 owner-approved 262 PRODUCT catalog exits, NOT category deletion.
-- THIS IS A WRITE TRANSACTION. Verify separately before executing.
BEGIN ISOLATION LEVEL SERIALIZABLE;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='120s';
SELECT pg_advisory_xact_lock(hashtext('karzar:tx-owner-001:exit262:158:160'));
"""
    first += sql_header(rows)
    first += """
DO $txexit$
DECLARE n integer; avail integer;
BEGIN
  IF current_database() <> 'karzar_staging' THEN
    RAISE EXCEPTION 'EXIT262 wrong database';
  END IF;
  IF current_setting('server_version_num')::integer < 140000 THEN
    RAISE EXCEPTION 'EXIT262 PostgreSQL 14+ required';
  END IF;
  IF (SELECT count(*) FROM kz_exit_expected)<>262
     OR (SELECT count(*) FROM kz_exit_expected WHERE category_id=158)<>196
     OR (SELECT count(*) FROM kz_exit_expected WHERE category_id=160)<>66 THEN
    RAISE EXCEPTION 'EXIT262 manifest cohort mismatch';
  END IF;
  IF (SELECT count(*) FROM products
      WHERE category_id=158 AND deleted_at IS NULL)<>196
     OR (SELECT count(*) FROM products
      WHERE category_id=160 AND deleted_at IS NULL)<>66 THEN
    RAISE EXCEPTION 'EXIT262 live category count drift';
  END IF;
  PERFORM p.id FROM products p JOIN kz_exit_expected e ON e.id=p.id
    ORDER BY p.id FOR UPDATE OF p;
  SELECT count(*), count(*) FILTER (WHERE p.is_available IS TRUE)
    INTO n, avail
  FROM products p JOIN kz_exit_expected e ON e.id=p.id
  WHERE p.deleted_at IS NULL AND p.is_active IS TRUE
    AND p.category_id=e.category_id AND p.sku=e.sku
    AND encode(sha256(convert_to(p.name,'UTF8')),'hex')=e.name_sha;
  IF n<>262 THEN RAISE EXCEPTION 'EXIT262 live identity mismatch %',n; END IF;
  IF avail<>167 THEN
    RAISE EXCEPTION 'EXIT262 availability drift % expected 167',avail;
  END IF;
  IF EXISTS (SELECT 1 FROM product_change_logs
             WHERE field_name='catalog_exit'
               AND reason='TX-OWNER-001 catalog_exit 262 cat158-160 2026-11-19') THEN
    RAISE EXCEPTION 'EXIT262 prior apply audit record present';
  END IF;
END;
$txexit$;

CREATE TEMP TABLE kz_exit_before ON COMMIT DROP AS
 SELECT p.id,p.is_active AS old_active,p.is_available AS old_available,
        p.deleted_at AS old_deleted_at,
        to_jsonb(p)-'deleted_at'-'is_active'-'is_available'-'updated_at' AS protected_json
 FROM products p JOIN kz_exit_expected e ON e.id=p.id;

CREATE TEMP TABLE kz_exit_changed ON COMMIT DROP AS
 WITH changed AS (
  UPDATE products p
  SET deleted_at=transaction_timestamp(),
      is_active=FALSE,
      is_available=FALSE
  FROM kz_exit_expected e
  WHERE p.id=e.id AND p.category_id=e.category_id
    AND p.deleted_at IS NULL AND p.is_active IS TRUE
  RETURNING p.id
 )
 SELECT id FROM changed;

DO $txexit$
DECLARE n integer; diff integer; logs integer;
BEGIN
  SELECT count(*) INTO n FROM kz_exit_changed;
  IF n<>262 THEN RAISE EXCEPTION 'EXIT262 update count drift %',n; END IF;
  SELECT count(*) INTO diff
  FROM kz_exit_before b JOIN products p ON p.id=b.id
  WHERE to_jsonb(p)-'deleted_at'-'is_active'-'is_available'-'updated_at'
        IS DISTINCT FROM b.protected_json;
  IF diff<>0 THEN
    RAISE EXCEPTION 'EXIT262 unrelated product fields changed %',diff;
  END IF;
  IF EXISTS (SELECT 1 FROM kz_exit_changed x JOIN products p ON p.id=x.id
     WHERE p.deleted_at IS NULL OR p.is_active IS DISTINCT FROM FALSE
         OR p.is_available IS DISTINCT FROM FALSE) THEN
    RAISE EXCEPTION 'EXIT262 post-state mismatch';
  END IF;
  INSERT INTO product_change_logs
    (product_id,field_name,old_value,new_value,reason,actor_user_id)
  SELECT b.id,'catalog_exit',
    jsonb_build_object('is_active',b.old_active,
      'is_available',b.old_available,'deleted_at',b.old_deleted_at)::text,
    jsonb_build_object('is_active',p.is_active,
      'is_available',p.is_available,'deleted_at',p.deleted_at)::text,
    'TX-OWNER-001 catalog_exit 262 cat158-160 2026-11-19',NULL
  FROM kz_exit_before b JOIN products p ON p.id=b.id
    JOIN kz_exit_changed x ON x.id=b.id;
  GET DIAGNOSTICS logs=ROW_COUNT;
  IF logs<>262 THEN RAISE EXCEPTION 'EXIT262 audit log mismatch %',logs; END IF;
  RAISE NOTICE 'TX_OWNER001_EXIT262_TRANSACTION_GATES_PASS moved=262 available_before=167 audit=262';
END;
$txexit$;
COMMIT;
"""
    return first


def prepare_postcheck(rows: list[dict[str, str]]) -> str:
    return ("""-- READ ONLY, returns one JSON object, no database writes.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
WITH kz_exit_expected(id,sku,category_id,name_sha) AS (
VALUES
""" + expected_values(rows) + """
)
SELECT json_build_object(
 'database',current_database(),
 'read_only',current_setting('transaction_read_only'),
 'expected', (SELECT count(*) FROM kz_exit_expected),
 'identities_match', (SELECT count(*) FROM kz_exit_expected e
   JOIN products p ON p.id=e.id
   WHERE p.sku=e.sku AND p.category_id=e.category_id
     AND encode(sha256(convert_to(p.name,'UTF8')),'hex')=e.name_sha),
 'soft_deleted_inactive_unavailable', (SELECT count(*) FROM kz_exit_expected e
   JOIN products p ON p.id=e.id WHERE p.deleted_at IS NOT NULL
     AND p.is_active IS FALSE AND p.is_available IS FALSE),
 'live_category_158', (SELECT count(*) FROM products
   WHERE category_id=158 AND deleted_at IS NULL),
 'live_category_160', (SELECT count(*) FROM products
   WHERE category_id=160 AND deleted_at IS NULL),
 'catalog_exit_audit_logs', (SELECT count(*) FROM product_change_logs
   WHERE field_name='catalog_exit'
     AND reason='TX-OWNER-001 catalog_exit 262 cat158-160 2026-11-19'),
 'audit_previously_available', (SELECT count(*) FROM product_change_logs
   WHERE field_name='catalog_exit'
     AND reason='TX-OWNER-001 catalog_exit 262 cat158-160 2026-11-19'
     AND (old_value::jsonb->>'is_available')::boolean IS TRUE)
);
ROLLBACK;
""")


def run(plan: Path, output: Path) -> dict:
    gate(not output.exists(), "OUTPUT_EXISTS")
    rows = cohort(plan)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(mode=0o700)
    apply = output / "EXIT262_OWNER_APPROVED_NOT_EXECUTED.sql"
    post = output / "POSTCHECK_READONLY.sql"
    apply.write_text(prepare_apply(rows), encoding="utf-8")
    post.write_text(prepare_postcheck(rows), encoding="utf-8")
    gate(apply.read_text().rstrip().endswith("COMMIT;")
         and "TX_OWNER001_EXIT262_TRANSACTION_GATES_PASS" in apply.read_text()
         and post.read_text().rstrip().endswith("ROLLBACK;"), "SQL_OUTPUT_INVALID")
    receipt = {
        "status": "PREPARED_NOT_EXECUTED",
        "source_plan_sha256": SOURCE_SHA256,
        "scope": "TX-OWNER-001 categories 158/160 only",
        "categories": TABLES,
        "rows": 262,
        "previously_available_expected": EXPECTED_AVAILABLE,
        "audit_reason": REASON,
        "mode": "SOFT_DELETE_NO_HARD_DELETE",
        "rollback": "Snapshot old_active/old_available/old_deleted_at in each catalog_exit log; full pg_dump backup required before APPLY. Separate rollback approval required.",
        "apply_file": apply.name, "apply_sha256": sha(apply),
        "postcheck_file": post.name, "postcheck_sha256": sha(post),
        "production_write": False, "db_access": "NONE",
    }
    (output / "PREPARED_NOT_EXECUTED_RECEIPT.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(run(a.plan, a.output), ensure_ascii=False, indent=2))
        print("TX_OWNER001_EXIT262_SQL_PREPARATION=PASS")
        return 0
    except (OSError, ValueError, KeyError, GateError) as error:
        print("EXIT262_NO_APPLY_BLOCKED: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
