"""Post-upgrade verification for Alembic SEV1 disposable restore rehearsal."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.alembic_sev1_fingerprints import (  # noqa: E402
    EXPECTED_MERGE_HEAD,
    assert_fingerprints_unchanged,
    collect_data_fingerprints,
    sha256_file_streaming,
    snapshot_alembic_version,
)
from scripts.ops.alembic_sev1_pg import PgTarget, RehearsalPgError, psql  # noqa: E402

EXPECTED_R0_SHA256 = "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674"
HERO_TABLES = (
    "hero_design_revisions",
    "hero_design_published",
    "hero_design_drafts",
)


class RehearsalVerifyError(RehearsalPgError):
    pass


def _run_repeat_alembic_upgrade_head(*, env: dict[str, str]) -> None:
    db = env.get("POSTGRES_DB", "")
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/ops/alembic_sev1_run_alembic.sh"), db, "upgrade", "head"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RehearsalVerifyError(
            f"repeat_alembic_upgrade_failed:{proc.stderr.strip() or proc.stdout.strip()}",
        )


def verify_rehearsal_outcome(
    target: PgTarget,
    *,
    before: dict[str, Any],
    alembic_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []

    try:
        alembic_after = snapshot_alembic_version(target)
    except RehearsalPgError as exc:
        raise RehearsalVerifyError(str(exc)) from exc

    if alembic_after.revision != EXPECTED_MERGE_HEAD:
        errors.append(f"alembic_head:{alembic_after.revision}!={EXPECTED_MERGE_HEAD}")
    if alembic_after.row_count != 1:
        errors.append(f"alembic_version_rows_after:{alembic_after.row_count}!=1")

    before_rows = before.get("alembic_version_rows_before")
    if before_rows is not None and int(before_rows) != 1:
        errors.append(f"alembic_version_rows_before:{before_rows}!=1")

    source_before = str(before.get("alembic_before") or "")
    if source_before and source_before != "d2e3f4a5b6c7":
        errors.append(f"source_revision:{source_before}!=d2e3f4a5b6c7")

    after_fps = collect_data_fingerprints(target)
    try:
        assert_fingerprints_unchanged(before=before, after=after_fps)
    except RehearsalPgError as exc:
        errors.append(str(exc))

    bbp = psql(target, "SELECT to_regclass('public.brand_price_operations') IS NOT NULL")
    if bbp.lower() != "t":
        errors.append("brand_price_operations_missing")

    attr = psql(
        target,
        "SELECT COUNT(*)::text FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'orders' "
        "AND column_name = 'acquisition_source'",
    )
    if attr != "1":
        errors.append("orders_acquisition_source_missing")

    trgm = psql(
        target,
        "SELECT COUNT(*)::text FROM pg_extension WHERE extname = 'pg_trgm'",
    )
    if trgm != "1":
        errors.append("lifecycle_pg_trgm_missing")

    lifecycle_ck = psql(
        target,
        "SELECT COUNT(*)::text FROM pg_constraint WHERE conname = 'ck_orders_status_lifecycle'",
    )
    if lifecycle_ck != "1":
        errors.append("lifecycle_ck_orders_status_missing")

    hero_count = psql(
        target,
        "SELECT COUNT(*)::text FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = ANY "
        "(ARRAY['hero_design_revisions','hero_design_published','hero_design_drafts'])",
    )
    if hero_count != "3":
        errors.append(f"hero_tables:{hero_count}!=3")

    for table in HERO_TABLES:
        exists = psql(
            target,
            f"SELECT to_regclass('public.{table}') IS NOT NULL",
        )
        if exists.lower() != "t":
            errors.append(f"hero_table_missing:{table}")

    r0_sha = psql(
        target,
        "SELECT pack_sha256 FROM hero_design_revisions "
        "WHERE status = 'published' ORDER BY created_at DESC LIMIT 1",
    )
    if r0_sha != EXPECTED_R0_SHA256:
        errors.append(f"hero_r0_sha:{r0_sha}!={EXPECTED_R0_SHA256}")

    published = psql(target, "SELECT COUNT(*)::text FROM hero_design_published WHERE id = 1")
    if published != "1":
        errors.append("hero_design_published_singleton_missing")

    ready = psql(target, "SELECT 1")
    if ready != "1":
        errors.append("database_not_ready")

    if errors:
        raise RehearsalVerifyError(";".join(errors))

    if alembic_env:
        mid_fps = dict(after_fps)
        _run_repeat_alembic_upgrade_head(env=alembic_env)
        alembic_repeat = snapshot_alembic_version(target)
        if alembic_repeat.revision != EXPECTED_MERGE_HEAD:
            raise RehearsalVerifyError(
                f"repeat_upgrade_head:{alembic_repeat.revision}!={EXPECTED_MERGE_HEAD}",
            )
        repeat_fps = collect_data_fingerprints(target)
        assert_fingerprints_unchanged(before=mid_fps, after=repeat_fps)

    return {
        "status": (
            "SYNTHETIC_REHEARSAL_COMPLETED"
            if os.environ.get("REHEARSAL_KIND") == "synthetic"
            else "DISPOSABLE_REHEARSAL_COMPLETED"
        ),
        "rehearsal_kind": os.environ.get("REHEARSAL_KIND", "backup_restore"),
        "timestamp_utc": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "alembic_before": source_before,
        "alembic_after": alembic_after.revision,
        "alembic_version_rows_before": before_rows,
        "alembic_version_rows_after": alembic_after.row_count,
        "ast_rows_before": before.get("ast_rows"),
        "ast_rows_after": after_fps.get("ast_rows"),
        "ast_content_fingerprint": after_fps.get("ast_content_fingerprint"),
        "products_active_count": after_fps.get("products_active_count"),
        "products_price_fingerprint": after_fps.get("products_price_fingerprint"),
        "orders_count": after_fps.get("orders_count"),
        "orders_monetary_fingerprint": after_fps.get("orders_monetary_fingerprint"),
        "brand_logo_fingerprint": after_fps.get("brand_logo_fingerprint"),
        "repeat_upgrade_noop_verified": bool(alembic_env),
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
        alembic_env = os.environ.copy()
        alembic_env.setdefault("POSTGRES_SERVER", target.host)
        alembic_env.setdefault("POSTGRES_PORT", target.port)
        alembic_env.setdefault("POSTGRES_USER", target.user)
        alembic_env.setdefault("POSTGRES_PASSWORD", target.password)
        alembic_env["POSTGRES_DB"] = target.database
        result = verify_rehearsal_outcome(target, before=before, alembic_env=alembic_env)
        backup_path = os.environ.get("BACKUP_SQL_GZ", "").strip()
        if backup_path:
            result["backup_sha256"] = sha256_file_streaming(backup_path)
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
