"""Seed synthetic catalog/commerce rows at Alembic revision d2e3 for SEV1 rehearsal."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.alembic_sev1_fingerprints import collect_rehearsal_before_snapshot  # noqa: E402
from scripts.ops.alembic_sev1_pg import PgTarget, psql  # noqa: E402

SYNTHETIC_BATCH_ID = "sev1-synthetic-rehearsal-001"
SYNTHETIC_SKU = "SEV1-SYNTHETIC-SKU"
SYNTHETIC_TRACKING = "SEV1SYNTH00000001"


def _seed_sql() -> str:
    return f"""
BEGIN;
INSERT INTO ast_catalog_execution_batches (
  batch_id, execution_state, cohort, mutation_plan, mutation_result, post_commit_verified
) VALUES (
  '{SYNTHETIC_BATCH_ID}',
  'verified',
  'synthetic',
  '{{"kind":"sev1_synthetic"}}'::jsonb,
  '{{"applied":true}}'::jsonb,
  true
) ON CONFLICT (batch_id) DO NOTHING;

INSERT INTO categories (name, slug)
VALUES ('SEV1 Synthetic Category', 'sev1-synthetic-category')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO brands (name, slug, logo_url)
VALUES (
  'SEV1 Synthetic Brand',
  'sev1-synthetic-brand',
  'https://example.invalid/sev1-synthetic-logo.png'
)
ON CONFLICT (slug) DO NOTHING;

INSERT INTO products (
  sku, slug, name, category_id, brand_id, base_price, stock_quantity,
  specifications, is_active, is_available
)
SELECT
  '{SYNTHETIC_SKU}',
  'sev1-synthetic-product',
  'SEV1 Synthetic Product',
  c.id,
  b.id,
  12345.67,
  0,
  '{{}}'::jsonb,
  true,
  true
FROM categories c
CROSS JOIN brands b
WHERE c.slug = 'sev1-synthetic-category'
  AND b.slug = 'sev1-synthetic-brand'
  AND NOT EXISTS (
    SELECT 1 FROM products p WHERE p.sku = '{SYNTHETIC_SKU}' AND p.deleted_at IS NULL
  );

INSERT INTO orders (
  tracking_code, mode, status, payment_status, estimated_total,
  customer_full_name, customer_phone
)
SELECT
  '{SYNTHETIC_TRACKING}',
  'purchase',
  'pending_payment',
  'unpaid',
  12345.67,
  'SEV1 Synthetic Customer',
  '09000000000'
WHERE NOT EXISTS (
  SELECT 1 FROM orders o WHERE o.tracking_code = '{SYNTHETIC_TRACKING}' AND o.deleted_at IS NULL
);
COMMIT;
"""


def main() -> int:
    target = PgTarget(
        host=os.environ["TARGET_PGHOST"].strip(),
        port=os.environ["TARGET_PGPORT"].strip(),
        user=os.environ["TARGET_PGUSER"].strip(),
        password=os.environ["TARGET_PGPASSWORD"],
        database=os.environ["REHEARSE_DB"].strip(),
    )
    psql(target, _seed_sql())
    snapshot = collect_rehearsal_before_snapshot(target)
    for key in sorted(snapshot):
        print(f"{key}={snapshot[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
