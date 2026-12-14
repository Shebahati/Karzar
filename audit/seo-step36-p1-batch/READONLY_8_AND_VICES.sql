-- Official SEO step36: fresh guarded preflight for 8 DASQUA and 65 vice-category rows.
-- SELECT only; no category, product, URL, title, price or menu mutations.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object(
 'type','metadata',
 'database',current_database(),
 'read_only',current_setting('transaction_read_only'),
 'timestamp_utc',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
 'db_identity',(SELECT system_identifier::text FROM pg_control_system())
);
WITH audit_categories(id) AS (
  VALUES (8),(56),(58),(65),(67),(98),(99)
)
SELECT jsonb_build_object(
 'type','category','id',c.id,'name',c.name,'slug',c.slug,
 'parent_id',c.parent_id,
 'direct_children',(SELECT count(*) FROM categories child WHERE child.parent_id=c.id),
 'public_direct',(SELECT count(*) FROM products p WHERE p.category_id=c.id AND p.deleted_at IS NULL AND p.is_active IS TRUE),
 'priced_available_direct',(SELECT count(*) FROM products p WHERE p.category_id=c.id AND p.deleted_at IS NULL AND p.is_active IS TRUE AND p.is_available IS TRUE AND p.base_price>0),
 'megamenu_hidden',c.megamenu_hidden,
 'meta_title',c.meta_title,
 'meta_description',c.meta_description
) FROM audit_categories a LEFT JOIN categories c ON c.id=a.id
ORDER BY a.id;
WITH wanted(id) AS (
 VALUES (1062),(1063),(1064),(1065),(1342),(1343),(1429),(1431)
)
SELECT jsonb_build_object(
 'type','target_product',
 'wanted_id',w.id,'id',p.id,
 'sku',p.sku,'slug',p.slug,'name',p.name,
 'category_id',p.category_id,'brand_id',p.brand_id,
 'brand_name',b.name,'manufacturer_code',p.manufacturer_code,
 'public',p.deleted_at IS NULL AND p.is_active IS TRUE,
 'available',p.is_available,'priced',p.base_price>0,
 'is_deleted',p.deleted_at IS NOT NULL,
 'specifications',p.specifications,
 'sample_title',p.meta_title
) FROM wanted w LEFT JOIN products p ON p.id=w.id
LEFT JOIN brands b ON b.id=p.brand_id
ORDER BY w.id;
SELECT jsonb_build_object(
 'type','vice_product','id',p.id,'sku',p.sku,
 'name',p.name,'category_id',p.category_id,'brand_id',p.brand_id,
 'public',p.deleted_at IS NULL AND p.is_active IS TRUE,
 'available',p.is_available,'priced',p.base_price>0
) FROM products p WHERE p.category_id=99
ORDER BY p.id;
WITH sample AS (
 SELECT p.*,row_number() OVER (PARTITION BY p.category_id ORDER BY p.id) AS rn
 FROM products p
 WHERE p.category_id IN (58,65)
 AND p.deleted_at IS NULL AND p.is_active IS TRUE
)
SELECT jsonb_build_object(
 'type','destination_sample','id',p.id,'sku',p.sku,
 'name',p.name,'category_id',p.category_id
) FROM sample p WHERE p.rn<=14
ORDER BY p.category_id,p.id;
COMMIT;
