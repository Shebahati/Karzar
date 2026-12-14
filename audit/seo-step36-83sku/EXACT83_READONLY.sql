-- SEO official Step36: frozen cohort of 83 flagged product IDs.
-- Transaction prevents accidental writes even if procedure evolves.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object(
 'type','snapshot_meta',
 'database',current_database(),
 'read_only',current_setting('transaction_read_only'),
 'timestamp_utc',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
 'expected_ids',83,
 'live_categories',(SELECT count(*) FROM categories)
);
WITH wanted(id) AS (
 SELECT unnest(ARRAY[2689,2690,2691,2692,2693,2722,2723,2724,2725,2726,2727,2728,2729,2730,2731,2732,2733,2734,2735,2736,2737,2738,2739,2478,2479,2482,2485,2989,2991,2994,2996,2997,2998,2999,3383,3465,3467,1062,1063,1064,1065,1269,1342,1343,1429,1431,3680,4036,4044,1268,1693,1705,3027,3028,3029,3030,3031,3032,3033,3034,3035,3036,3037,3038,3039,3040,3041,3042,3043,3044,3045,3048,3049,3050,3051,3052,6197,6198,6199,2659,3391,3392,3396]::int[])
)
SELECT jsonb_build_object(
 'type','product','expected_id',w.id,
 'id',p.id,
 'sku',p.sku,
 'name',p.name,
 'brand',b.name,
 'manufacturer_code',p.manufacturer_code,
 'category_id',p.category_id,
 'category_name',c.name,
 'category_slug',c.slug,
 'is_active',p.is_active,
 'is_available',p.is_available,
 'is_deleted',p.deleted_at IS NOT NULL,
 'positive_price',coalesce(p.base_price>0,false),
 'product_type_id',p.product_type_id,
 'technical_specs',coalesce(p.specifications->'technical_specs','{}'::jsonb),
 'description',left(coalesce(p.description,''),500),
 'short_description',left(coalesce(p.short_description,''),300)
)
FROM wanted w
LEFT JOIN products p ON p.id=w.id
LEFT JOIN categories c ON c.id=p.category_id
LEFT JOIN brands b ON b.id=p.brand_id
ORDER BY w.id;
COMMIT;
