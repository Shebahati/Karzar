"""Sanitized before/after fingerprints for Alembic SEV1 rehearsal (counts + hashes only)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from scripts.ops.alembic_sev1_pg import PgTarget, RehearsalPgError, psql

EXPECTED_SOURCE_REVISION = "d2e3f4a5b6c7"
EXPECTED_MERGE_HEAD = "j0k1l2m3n4o5"


class RehearsalFingerprintError(RehearsalPgError):
    pass


@dataclass(frozen=True)
class AlembicVersionSnapshot:
    revision: str
    row_count: int


def sha256_file_streaming(path: str, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_alembic_version(target: PgTarget) -> AlembicVersionSnapshot:
    row_count_raw = psql(target, "SELECT COUNT(*)::text FROM alembic_version")
    row_count = int(row_count_raw)
    if row_count != 1:
        raise RehearsalFingerprintError(f"alembic_version_row_count:{row_count}!=1")
    revision = psql(target, "SELECT version_num FROM alembic_version LIMIT 1")
    return AlembicVersionSnapshot(revision=revision, row_count=row_count)


def collect_data_fingerprints(target: PgTarget) -> dict[str, Any]:
    """Aggregate fingerprints; no row-level customer payload in output."""
    ast_count = psql(target, "SELECT COUNT(*)::text FROM ast_catalog_execution_batches")
    ast_fp = psql(
        target,
        "SELECT COALESCE("
        "md5(string_agg("
        "ast_catalog_execution_batches.batch_id || '|' || execution_state || '|' || cohort, "
        "';' ORDER BY ast_catalog_execution_batches.batch_id)), "
        "'') "
        "FROM ast_catalog_execution_batches",
    )
    products_count = psql(
        target,
        "SELECT COUNT(*)::text FROM products WHERE deleted_at IS NULL",
    )
    products_fp = psql(
        target,
        "SELECT COALESCE("
        "md5(string_agg("
        "id::text || '|' || sku || '|' || COALESCE(base_price::text, ''), "
        "';' ORDER BY id)), "
        "'') "
        "FROM products WHERE deleted_at IS NULL",
    )
    orders_count = psql(target, "SELECT COUNT(*)::text FROM orders WHERE deleted_at IS NULL")
    orders_fp = psql(
        target,
        "SELECT COALESCE("
        "md5(string_agg("
        "id::text || '|' || status || '|' || payment_status || '|' || "
        "COALESCE(estimated_total::text, ''), "
        "';' ORDER BY id)), "
        "'') "
        "FROM orders WHERE deleted_at IS NULL",
    )
    brand_logos_fp = psql(
        target,
        "SELECT COALESCE("
        "md5(string_agg("
        "id::text || '|' || COALESCE(logo_url, ''), "
        "';' ORDER BY id)), "
        "'') "
        "FROM brands",
    )
    brands_count = psql(target, "SELECT COUNT(*)::text FROM brands")
    return {
        "ast_rows": ast_count,
        "ast_content_fingerprint": ast_fp,
        "products_active_count": products_count,
        "products_price_fingerprint": products_fp,
        "orders_count": orders_count,
        "orders_monetary_fingerprint": orders_fp,
        "brands_count": brands_count,
        "brand_logo_fingerprint": brand_logos_fp,
    }


def collect_rehearsal_before_snapshot(target: PgTarget) -> dict[str, Any]:
    alembic = snapshot_alembic_version(target)
    if alembic.revision != EXPECTED_SOURCE_REVISION:
        raise RehearsalFingerprintError(
            f"source_revision:{alembic.revision}!={EXPECTED_SOURCE_REVISION}",
        )
    payload = collect_data_fingerprints(target)
    payload["alembic_before"] = alembic.revision
    payload["alembic_version_rows_before"] = alembic.row_count
    return payload


def assert_fingerprints_unchanged(*, before: dict[str, Any], after: dict[str, Any]) -> None:
    keys = (
        "ast_content_fingerprint",
        "products_price_fingerprint",
        "orders_monetary_fingerprint",
        "brand_logo_fingerprint",
        "ast_rows",
        "products_active_count",
        "orders_count",
        "brands_count",
    )
    errors: list[str] = []
    for key in keys:
        if str(before.get(key)) != str(after.get(key)):
            errors.append(f"{key}:{before.get(key)}!={after.get(key)}")
    if errors:
        raise RehearsalFingerprintError(";".join(errors))
