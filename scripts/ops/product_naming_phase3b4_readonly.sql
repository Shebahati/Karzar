-- Product Naming Phase 3B4: READ-ONLY live census (2026-11-03).
-- psql script. Never use as an APPLY plan. No INSERT/UPDATE/DELETE/DDL.
-- Verify the connecting host and account independently before running.
\set ON_ERROR_STOP on
\pset pager off
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;

-- Fail-closed LIVE identity gate. The DB name karzar_staging is historically LIVE.
-- Requires permission to inspect pg_control_system(); missing privilege = STOP.
SELECT (
  current_database() = 'karzar_staging'
  AND current_setting('transaction_read_only') = 'on'
  AND (SELECT plane FROM environment_identity WHERE id = 1) = 'live'
  AND (SELECT system_identifier::text FROM pg_control_system()) = '7664189378775347234'
)::text AS identity_gate_ok \gset

\if :identity_gate_ok
  \echo 'IDENTITY_GATE=PASS; READ_ONLY=ON; continuing.'
\else
  \echo 'STOP: LIVE identity gate failed. No catalog query is authorized.'
  ROLLBACK;
  -- ON_ERROR_STOP makes this a non-zero psql exit, not a misleading success.
  SELECT 1/0 AS fail_closed_identity_gate;
  \quit
\endif

-- 1. Current live census. Sellability is a commerce policy, NOT name readiness.
SELECT current_database() AS db_name,
       current_setting('transaction_read_only') AS read_only,
       COUNT(*) AS non_deleted,
       COUNT(*) FILTER (WHERE is_active AND is_available AND base_price IS NOT NULL) AS sellable,
       COUNT(*) FILTER (WHERE is_active AND is_available AND base_price IS NOT NULL AND manufacturer_code IS NOT NULL) AS sellable_with_verified_code,
       COUNT(*) FILTER (WHERE is_active AND is_available AND base_price IS NOT NULL AND product_type_id IS NOT NULL) AS sellable_with_product_type
FROM products
WHERE deleted_at IS NULL;

-- 2. Historical frozen 44-ID reclassification cohort vs today's live state.
-- historical_old_pt and historical_target_pt are audit metadata, not authorization.
WITH frozen(product_id, historical_oem, historical_old_pt, historical_target_pt) AS (
  VALUES
  (1775, '1106-301', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1776, '1106-302', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1778, '1106-502', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1779, '1106-503', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1780, '1106-505', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1782, '1106-602', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1783, '1106-603', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1784, '1106-802', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1829, '1170-300', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1847, '1215-1032', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1848, '1215-1052', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1849, '1215-322', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1850, '1215-392', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1851, '1215-522', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1852, '1215-532', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1853, '1215-622', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1854, '1215-822', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1856, '1236-394', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1857, '1236-524', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (1939, '3127-300', 'BORE_GAUGE', 'INSIDE_MICROMETER'),
  (2046, '4912-100', 'LEVEL', 'DIGITAL_LEVEL'),
  (2089, '7247-150', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (2090, '7247-200', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (2091, '7247-300', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (2092, '7261-150', 'DIVIDER', 'INSIDE_SPRING_CALIPER'),
  (2093, '7261-200', 'DIVIDER', 'INSIDE_SPRING_CALIPER'),
  (2094, '7261-300', 'DIVIDER', 'INSIDE_SPRING_CALIPER'),
  (2095, '7262-150', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (2096, '7262-200', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (2097, '7262-300', 'DIVIDER', 'OUTSIDE_SPRING_CALIPER'),
  (3676, '4833-1', 'TAPER_GAUGE', 'GAP_TAPER_GAUGE'),
  (3896, '1106-1005', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (3897, '1106-1503', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (3898, '1106-2002', 'GEN_CALIPER', 'LONG_JAW_CALIPER'),
  (3919, '2198-2', 'LEVEL', 'DIGITAL_LEVEL'),
  (4033, '4829-1', 'TAPER_GAUGE', 'TAPER_GAUGE_SET'),
  (4037, '4833-2', 'TAPER_GAUGE', 'GAP_TAPER_GAUGE'),
  (4039, '4833-3', 'TAPER_GAUGE', 'GAP_TAPER_GAUGE'),
  (4040, '4833-4', 'TAPER_GAUGE', 'GAP_TAPER_GAUGE'),
  (4045, '4837-1', 'TAPER_GAUGE', 'TAPER_GAUGE_SET'),
  (4051, '4852-15', 'TAPER_GAUGE', 'TAPER_BORE_GAUGE'),
  (4053, '4852-30', 'TAPER_GAUGE', 'TAPER_BORE_GAUGE'),
  (4054, '4852-3', 'TAPER_GAUGE', 'TAPER_BORE_GAUGE'),
  (4056, '4917-30', 'LEVEL', 'LASER_LEVEL')
),
fact_counts AS (
  SELECT k.entity_id AS product_id,
         COUNT(*) FILTER (WHERE k.status = 'published') AS published_now,
         COUNT(*) FILTER (WHERE k.status = 'asserted') AS asserted_now,
         COUNT(*) FILTER (WHERE k.status = 'disputed') AS disputed_now,
         COUNT(*) FILTER (WHERE k.status = 'deprecated') AS deprecated_now
  FROM knowledge_facts k
  WHERE k.entity_id IN (SELECT product_id FROM frozen)
  GROUP BY k.entity_id
),
reconciled AS (
  SELECT f.product_id, f.historical_oem, f.historical_old_pt,
         f.historical_target_pt, p.name AS current_name,
         p.manufacturer_code AS current_oem,
         pt.code AS current_pt,
         p.deleted_at,
         COALESCE(fc.published_now, 0) AS published_now,
         COALESCE(fc.asserted_now, 0) AS asserted_now,
         COALESCE(fc.disputed_now, 0) AS disputed_now,
         COALESCE(fc.deprecated_now, 0) AS deprecated_now,
         CASE
           WHEN p.id IS NULL OR p.deleted_at IS NOT NULL THEN 'MISSING_OR_DELETED'
           WHEN p.manufacturer_code IS DISTINCT FROM f.historical_oem THEN 'OEM_DRIFT_REVIEW'
           WHEN pt.code IS DISTINCT FROM f.historical_old_pt THEN 'PT_DRIFT_REVIEW'
           WHEN COALESCE(fc.published_now, 0) = 0 THEN 'PUBLISHED_FACT_COUNT_DRIFT_REVIEW'
           ELSE 'BLOCKED_PENDING_RECLASSIFICATION'
         END AS review_state
  FROM frozen f
  LEFT JOIN products p ON p.id = f.product_id
  LEFT JOIN product_types pt ON pt.id = p.product_type_id
  LEFT JOIN fact_counts fc ON fc.product_id = f.product_id
)
SELECT product_id, historical_oem, current_oem, historical_old_pt,
       historical_target_pt, current_pt, published_now, asserted_now,
       disputed_now, deprecated_now, review_state
FROM reconciled ORDER BY product_id;

-- 3. Ranked sample only; candidates are NOT approved for automatic rename.
-- Ordering prefers structured identity completeness; base_price is merely a
-- commercial triage proxy (not GMV). This is NOT a HIGH governance score.
WITH sample AS (
  SELECT p.id, p.sku, p.name, p.manufacturer_code,
         b.name AS brand, pt.code AS product_type_code, pt.status AS pt_status,
         ptd.id AS active_definition_id, p.base_price, p.slug,
         CASE
           WHEN p.manufacturer_code IS NOT NULL AND b.id IS NOT NULL
                AND pt.status = 'active' AND ptd.id IS NOT NULL
             THEN 'STRUCTURED_FIELDS_PRESENT_REVIEW_REQUIRED'
           WHEN p.manufacturer_code IS NULL THEN 'OEM_IDENTITY_MISSING'
           WHEN p.product_type_id IS NULL THEN 'PRODUCT_TYPE_MISSING'
           WHEN pt.status IS DISTINCT FROM 'active' OR ptd.id IS NULL
             THEN 'PRODUCT_TYPE_DEFINITION_NOT_ACTIVE'
           ELSE 'OTHER_GOVERNANCE_REVIEW_REQUIRED'
         END AS triage_class
  FROM products p
  LEFT JOIN brands b ON b.id = p.brand_id
  LEFT JOIN product_types pt ON pt.id = p.product_type_id
  LEFT JOIN product_type_definitions ptd
    ON ptd.product_type_id = p.product_type_id AND ptd.status = 'active'
  WHERE p.deleted_at IS NULL
    AND p.is_active IS TRUE AND p.is_available IS TRUE
    AND p.base_price IS NOT NULL
    -- Protect the 47 historically applied Phase 2F names from casual replay.
    -- Exact ID set from audit/product-naming-phase2f-real-apply/RECOVERY_TARGETS.csv
    -- (current live drift still must be verified independently).
    AND p.id NOT IN (1800, 1828, 1833, 1878, 1879, 1880, 1883, 1892, 1901, 1902, 1904, 1905, 1906, 1907, 2028, 2032, 2034, 2101, 2102, 3575, 3578, 3580, 3581, 3583, 3614, 3615, 3616, 3619, 3621, 3622, 3678, 3680, 3720, 3721, 3756, 3757, 3814, 3825, 3826, 3827, 3841, 4036, 4046, 4076, 4082, 4084, 4112)
)
SELECT id, sku, name, manufacturer_code, brand,
       product_type_code, pt_status, active_definition_id,
       base_price, slug, triage_class
FROM sample
ORDER BY CASE triage_class
           WHEN 'STRUCTURED_FIELDS_PRESENT_REVIEW_REQUIRED' THEN 0
           WHEN 'OEM_IDENTITY_MISSING' THEN 2
           ELSE 1
         END,
         base_price DESC, id ASC
LIMIT 50;

ROLLBACK;
-- END: no writes and no persistent transaction changes.
