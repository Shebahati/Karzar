import type { CategoryFlat } from "@/types/category";

/**
 * Canon D1 authority: the API validates true L1 roots by parent_id IS NULL.
 * Depth is derived presentation data and must not independently qualify a row.
 */
export function selectMegamenuL1Roots(categories: CategoryFlat[]): CategoryFlat[] {
  return categories
    .filter((category) => category.parent_id == null)
    .sort((a, b) => a.name.localeCompare(b.name, "fa") || a.id - b.id);
}
