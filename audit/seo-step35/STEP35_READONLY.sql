-- SEO Step35: authoritative category subtree inventory.
-- SELECT statements only, inside one REPEATABLE READ READ ONLY snapshot.
-- Never treat zero directly assigned products as a completely empty category.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object(
  'type','snapshot_meta',
  'database',current_database(),
  'read_only',current_setting('transaction_read_only'),
  'timestamp_utc',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
  'category_count',(SELECT count(*) FROM categories),
  'products_not_deleted',(SELECT count(*) FROM products WHERE deleted_at IS NULL),
  'products_public',(SELECT count(*) FROM products WHERE deleted_at IS NULL AND is_active IS TRUE)
);
WITH RECURSIVE
  subtree_map(root_id, desc_id, visited) AS (
    SELECT id, id, ARRAY[id] FROM categories
    UNION ALL
    SELECT sm.root_id, child.id, sm.visited || child.id
    FROM subtree_map sm
    JOIN categories child ON child.parent_id=sm.desc_id
    WHERE NOT child.id=ANY(sm.visited) AND array_length(sm.visited,1) < 8
  ),
  direct AS (
    SELECT p.category_id AS cid,
      count(*) FILTER (WHERE p.deleted_at IS NULL) AS nondeleted,
      count(*) FILTER (WHERE p.deleted_at IS NULL AND p.is_active IS TRUE) AS public,
      count(*) FILTER (
        WHERE p.deleted_at IS NULL AND p.is_active IS TRUE AND p.is_available IS TRUE
      ) AS available,
      count(*) FILTER (
        WHERE p.deleted_at IS NULL AND p.is_active IS TRUE
          AND p.is_available IS TRUE AND p.base_price > 0
      ) AS priced_available,
      count(*) FILTER (
        WHERE p.deleted_at IS NULL AND p.is_active IS TRUE
          AND (p.base_price IS NULL OR p.base_price <= 0)
      ) AS unpriced_public
    FROM products p
    GROUP BY p.category_id
  ),
  subtree AS (
    SELECT sm.root_id AS cid,
      sum(coalesce(d.nondeleted,0)) AS nondeleted,
      sum(coalesce(d.public,0)) AS public,
      sum(coalesce(d.available,0)) AS available,
      sum(coalesce(d.priced_available,0)) AS priced_available,
      sum(coalesce(d.unpriced_public,0)) AS unpriced_public,
      count(*)-1 AS descendants
    FROM subtree_map sm
    LEFT JOIN direct d ON d.cid=sm.desc_id
    GROUP BY sm.root_id
  ),
  children AS (
    SELECT parent_id AS cid,count(*) AS direct_children FROM categories
    WHERE parent_id IS NOT NULL GROUP BY parent_id
  )
SELECT jsonb_build_object(
  'type','category',
  'id',c.id,'name',c.name,'slug',c.slug,'parent_id',c.parent_id,
  'megamenu_hidden',c.megamenu_hidden,
  'megamenu_as_leaf',c.megamenu_as_leaf,
  'has_meta_title',nullif(btrim(coalesce(c.meta_title,'')),'') IS NOT NULL,
  'has_meta_description',nullif(btrim(coalesce(c.meta_description,'')),'') IS NOT NULL,
  'has_image_url',nullif(btrim(coalesce(c.image_url,'')),'') IS NOT NULL,
  'direct_children',coalesce(k.direct_children,0),
  'descendants',coalesce(t.descendants,0),
  'direct_nondeleted',coalesce(d.nondeleted,0),
  'direct_public',coalesce(d.public,0),
  'direct_available',coalesce(d.available,0),
  'direct_priced_available',coalesce(d.priced_available,0),
  'direct_unpriced_public',coalesce(d.unpriced_public,0),
  'subtree_nondeleted',coalesce(t.nondeleted,0),
  'subtree_public',coalesce(t.public,0),
  'subtree_available',coalesce(t.available,0),
  'subtree_priced_available',coalesce(t.priced_available,0),
  'subtree_unpriced_public',coalesce(t.unpriced_public,0),
  'sample_direct_products',COALESCE(samples.rows,'[]'::jsonb)
)
FROM categories c
LEFT JOIN direct d ON d.cid=c.id
LEFT JOIN subtree t ON t.cid=c.id
LEFT JOIN children k ON k.cid=c.id
LEFT JOIN LATERAL (
  SELECT jsonb_agg(jsonb_build_object(
    'sku',a.sku,'name',a.name,
    'available',a.is_available,'priced',a.base_price > 0
  ) ORDER BY a.id) AS rows
  FROM (
    SELECT id,sku,name,is_available,base_price
    FROM products p
    WHERE p.category_id=c.id AND p.deleted_at IS NULL AND p.is_active IS TRUE
    ORDER BY p.id LIMIT 3
  ) a
) samples ON TRUE
ORDER BY c.id;
COMMIT;
