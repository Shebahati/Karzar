"""Post-upgrade verification for Alembic SEV1 disposable restore rehearsal."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

EXPECTED_SOURCE_REVISION = "d2e3f4a5b6c7"
EXPECTED_MERGE_HEAD = "j0k1l2m3n4o5"
EXPECTED_R0_SHA256 = "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674"
HERO_TABLES = (
    "hero_design_revisions",
    "hero_design_published",
    "hero_design_drafts",
)


@dataclass(frozen=True)
class PgTarget:
    host: str
    port: str
    user: str
    password: str
    database: str


class RehearsalVerifyError(Exception):
    pass


def _psql(target: PgTarget, sql: str) -> str:
    env = os.environ.copy()
    env["PGPASSWORD"] = target.password
    proc = subprocess.run(
        [
            "psql",
            "-h",
            target.host,
            "-p",
            target.port,
            "-U",
            target.user,
            "-d",
            target.database,
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-c",
            sql,
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RehearsalVerifyError(proc.stderr.strip() or proc.stdout.strip())
    return (proc.stdout or "").strip()


def verify_rehearsal_outcome(
    target: PgTarget,
    *,
    before: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []

    alembic_after = _psql(target, "SELECT version_num FROM alembic_version LIMIT 1")
    if alembic_after != EXPECTED_MERGE_HEAD:
        errors.append(f"alembic_head:{alembic_after}!={EXPECTED_MERGE_HEAD}")

    source_before = str(before.get("alembic_before") or "")
    if source_before != EXPECTED_SOURCE_REVISION:
        errors.append(f"source_revision:{source_before}!={EXPECTED_SOURCE_REVISION}")

    ast_before = before.get("ast_rows_before")
    ast_after = _psql(
        target,
        "SELECT COUNT(*)::text FROM ast_catalog_execution_batches",
    )
    if str(ast_before) != ast_after:
        errors.append(f"ast_row_count:{ast_before}!={ast_after}")

    products_before = str(before.get("products_before") or "")
    products_after = _psql(
        target,
        "SELECT COUNT(*)::text FROM products WHERE deleted_at IS NULL",
    )
    if products_before != products_after:
        errors.append(f"products_count:{products_before}!={products_after}")

    bbp = _psql(target, "SELECT to_regclass('public.brand_price_operations') IS NOT NULL")
    if bbp.lower() != "t":
        errors.append("brand_price_operations_missing")

    attr = _psql(
        target,
        "SELECT COUNT(*)::text FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'orders' "
        "AND column_name = 'acquisition_source'",
    )
    if attr != "1":
        errors.append("orders_acquisition_source_missing")

    trgm = _psql(
        target,
        "SELECT COUNT(*)::text FROM pg_extension WHERE extname = 'pg_trgm'",
    )
    if trgm != "1":
        errors.append("lifecycle_pg_trgm_missing")

    lifecycle_ck = _psql(
        target,
        "SELECT COUNT(*)::text FROM pg_constraint WHERE conname = 'ck_orders_status_lifecycle'",
    )
    if lifecycle_ck != "1":
        errors.append("lifecycle_ck_orders_status_missing")

    hero_count = _psql(
        target,
        "SELECT COUNT(*)::text FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = ANY "
        "(ARRAY['hero_design_revisions','hero_design_published','hero_design_drafts'])",
    )
    if hero_count != "3":
        errors.append(f"hero_tables:{hero_count}!=3")

    for table in HERO_TABLES:
        exists = _psql(
            target,
            f"SELECT to_regclass('public.{table}') IS NOT NULL",
        )
        if exists.lower() != "t":
            errors.append(f"hero_table_missing:{table}")

    r0_sha = _psql(
        target,
        "SELECT pack_sha256 FROM hero_design_revisions "
        "WHERE status = 'published' ORDER BY created_at DESC LIMIT 1",
    )
    if r0_sha != EXPECTED_R0_SHA256:
        errors.append(f"hero_r0_sha:{r0_sha}!={EXPECTED_R0_SHA256}")

    published = _psql(target, "SELECT COUNT(*)::text FROM hero_design_published WHERE id = 1")
    if published != "1":
        errors.append("hero_design_published_singleton_missing")

    ready = _psql(target, "SELECT 1")
    if ready != "1":
        errors.append("database_not_ready")

    if errors:
        raise RehearsalVerifyError(";".join(errors))

    return {
        "status": "DISPOSABLE_REHEARSAL_COMPLETED",
        "alembic_before": source_before,
        "alembic_after": alembic_after,
        "ast_rows_before": ast_before,
        "ast_rows_after": ast_after,
        "products_before": products_before,
        "products_after": products_after,
        "hero_r0_sha256": r0_sha,
        "expected_merge_head": EXPECTED_MERGE_HEAD,
    }


def write_report(path: str, payload: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2) + "\n")


def main() -> int:
    try:
        target = PgTarget(
            host=os.environ["TARGET_PGHOST"].strip(),
            port=os.environ["TARGET_PGPORT"].strip(),
            user=os.environ["TARGET_PGUSER"].strip(),
            password=os.environ["TARGET_PGPASSWORD"],
            database=os.environ["REHEARSE_DB"].strip(),
        )
        before = json.loads(os.environ.get("REHEARSAL_BEFORE_JSON", "{}"))
        result = verify_rehearsal_outcome(target, before=before)
        backup_path = os.environ.get("BACKUP_SQL_GZ", "")
        if backup_path:
            result["backup_sha256"] = hashlib.sha256(open(backup_path, "rb").read()).hexdigest()
        result.update(json.loads(os.environ.get("REHEARSAL_ISOLATION_PROOF_JSON", "{}")))
        write_report(os.environ["REHEARSAL_EVIDENCE_PATH"], result)
        print(json.dumps(result, indent=2))
        return 0
    except (RehearsalVerifyError, json.JSONDecodeError, KeyError, OSError) as exc:
        payload = {
            "status": "DISPOSABLE_REHEARSAL_FAILED",
            "stage": "verify",
            "error": str(exc),
        }
        evidence = os.environ.get("REHEARSAL_EVIDENCE_PATH")
        if evidence:
            write_report(evidence, payload)
        print(json.dumps(payload, indent=2), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
