import type { CategoryFlat, CategoryTreeNode } from "@/types/category";

/**
 * The FastAPI storefront GET /categories/tree currently returns a direct array,
 * while older callers sometimes expect { data: [...] }. Accept both shapes,
 * but fail closed on malformed responses instead of pretending there are no L1s.
 */
export function parseCategoryTreeResponse(raw: unknown): CategoryTreeNode[] {
  const data = Array.isArray(raw)
    ? raw
    : raw && typeof raw === "object" && "data" in raw
      ? (raw as { data: unknown }).data
      : null;
  if (!Array.isArray(data)) {
    throw new Error("Unexpected categories/tree API response; cannot determine L1 roots");
  }
  return data as CategoryTreeNode[];
}

/** Mirror app.utils.category_depth — products attach to leaf depth 2 or 3 (not L1). */
export const MAX_CATEGORY_DEPTH = 3;
export const MIN_PRODUCT_CATEGORY_DEPTH = 2;

/** Flatten nested tree into rows with depth, breadcrumb, and leaf metadata. */
export function flattenCategoryTree(
  nodes: CategoryTreeNode[],
  ancestorIds: number[] = [],
  ancestorNames: string[] = [],
  depth = 1,
): CategoryFlat[] {
  const rows: CategoryFlat[] = [];
  for (const node of nodes) {
    const breadcrumb = [...ancestorNames, node.name];
    const isLeaf = node.subcategories.length === 0;
    rows.push({
      id: node.id,
      name: node.name,
      parent_id: node.parent_id,
      depth,
      is_leaf: isLeaf,
      is_selectable: isSelectableProductCategory(depth, isLeaf),
      breadcrumb,
      ancestor_ids: ancestorIds,
    });
    rows.push(
      ...flattenCategoryTree(
        node.subcategories,
        [...ancestorIds, node.id],
        breadcrumb,
        depth + 1,
      ),
    );
  }
  return rows;
}

/** Product leaves: depth 2 or 3 with no children (not L1 roots). */
export function isSelectableProductCategory(depth: number, isLeaf: boolean): boolean {
  return (
    isLeaf &&
    depth >= MIN_PRODUCT_CATEGORY_DEPTH &&
    depth <= MAX_CATEGORY_DEPTH
  );
}

/**
 * Enrich a flat parent_id list with depth metadata when the API omits it.
 * Useful when only id/name/parent_id are available.
 */
export function enrichFlatCategories(categories: CategoryFlat[]): CategoryFlat[] {
  const byId = new Map(categories.map((c) => [c.id, c]));
  const childCount = new Map<number, number>();

  for (const category of categories) {
    if (category.parent_id != null) {
      childCount.set(category.parent_id, (childCount.get(category.parent_id) ?? 0) + 1);
    }
  }

  return categories.map((category) => {
    const chain: CategoryFlat[] = [];
    const visited = new Set<number>();
    let current: CategoryFlat | undefined = category;

    while (current) {
      if (visited.has(current.id)) break;
      visited.add(current.id);
      chain.push(current);
      current =
        current.parent_id != null ? byId.get(current.parent_id) : undefined;
    }

    const depth = category.depth ?? chain.length;
    const isLeaf = category.is_leaf ?? (childCount.get(category.id) ?? 0) === 0;
    const breadcrumb =
      category.breadcrumb?.length > 0
        ? category.breadcrumb
        : [...chain].reverse().map((node) => node.name);
    const ancestorIds =
      category.ancestor_ids?.length > 0
        ? category.ancestor_ids
        : chain
            .slice(1)
            .map((node) => node.id)
            .reverse();

    return {
      ...category,
      depth,
      is_leaf: isLeaf,
      breadcrumb,
      ancestor_ids: ancestorIds,
      is_selectable: isSelectableProductCategory(depth, isLeaf),
    };
  });
}
