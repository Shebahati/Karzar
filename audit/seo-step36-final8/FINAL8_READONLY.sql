-- SEO STEP36: preflight only. No UPDATE/DELETE/DDL.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object('type','meta','db',current_database(),'read_only',current_setting('transaction_read_only'),'utc',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'));
WITH candidates(id,expected_sku,target_category_id) AS (
 VALUES (1062,'1041-0005',65),(1063,'1041-0007',65),(1064,'1041-2205',65),(1065,'1041-2215',65),(1342,'4127-0005',58),(1343,'4137-4005',58),(1429,'4511-5117',58),(1431,'4511-5119',58)
)
SELECT jsonb_build_object('type','product','expected_id',w.id,'expected_sku',w.expected_sku,'target_category_id',w.target_category_id,
 'id',p.id,'sku',p.sku,'manufacturer_code',p.manufacturer_code,'name',p.name,'brand_id',p.brand_id,'category_id',p.category_id,
 'is_active',p.is_active,'is_deleted',p.deleted_at IS NOT NULL,'is_available',p.is_available,'positive_price',coalesce(p.base_price>0,false),
 'slug',p.slug)
FROM candidates w LEFT JOIN products p ON p.id=w.id ORDER BY w.id;
SELECT jsonb_build_object('type','category','id',c.id,'name',c.name,'parent_id',c.parent_id,'slug',c.slug)
FROM categories c WHERE c.id IN (58,65,67) ORDER BY c.id;
COMMIT;
