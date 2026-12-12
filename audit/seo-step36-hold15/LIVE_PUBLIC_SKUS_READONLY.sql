-- Official SEO Step36 P1 HOLD-15: exact public-SKU census, READ ONLY.
-- 15 category IDs from official P1 market validation snapshot 2026-12-12.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object(
 'type','audit_metadata','database',current_database(),
 'read_only',current_setting('transaction_read_only'),
 'timestamp_utc',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
 'target_ids',jsonb_build_array(9,49,8,163,67,164,114,98,216,71,80,99,21,27,119),
 'total_public',(SELECT count(*) FROM products WHERE is_active IS TRUE AND deleted_at IS NULL)
);
WITH RECURSIVE scoped AS (
  SELECT id FROM categories WHERE id IN (9,49,8,163,67,164,114,98,216,71,80,99,21,27,119)
  UNION
  SELECT c.id FROM categories c JOIN scoped s ON c.parent_id=s.id
)
SELECT jsonb_build_object(
  'type','sku',
  'id',p.id,
  'sku',p.sku,
  'name',p.name,
  'category_id',p.category_id,
  'brand_name',b.name,
  'available',p.is_available,
  'positive_price',coalesce(p.base_price>0,false),
  'product_type_id',p.product_type_id
)
FROM products p
LEFT JOIN brands b ON b.id=p.brand_id
WHERE p.is_active IS TRUE AND p.deleted_at IS NULL
  AND p.category_id IN (SELECT id FROM scoped)
ORDER BY p.category_id,p.id;
COMMIT;
