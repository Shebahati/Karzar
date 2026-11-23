import { describe, expect, it } from "vitest";
import type { CategoryFlat } from "@/types/category";
import { selectMegamenuL1Roots } from "./megamenu-l1-roots";

const cat = (id: number, name: string, parent_id: number | null, depth: number): CategoryFlat => ({
  id, name, parent_id, depth,
  slug: `category-${id}`, is_leaf: true, is_selectable: true,
  breadcrumb: [name], ancestor_ids: parent_id == null ? [] : [parent_id],
});

describe("Canonical megamenu L1 root selector", () => {
  it("uses only parent_id NULL, never depth===1 as an alternate authority", () => {
    const categories = [
      cat(1, "ریشه", null, 1),
      cat(2, "دستهٔ فرزند", 1, 1), // malformed depth; API must reject as an L1 root
      cat(3, "فرزند عمیق", 1, 2),
      cat(4, "ریشهٔ دیگری", null, 0), // depth cache absent/stale
    ];
    expect(selectMegamenuL1Roots(categories).map((c) => c.id).sort()).toEqual([1, 4]);
  });

  it("does not mutate the input order", () => {
    const source = [cat(9, "ب", null, 1), cat(4, "آ", null, 1)];
    const original = source.map((c) => c.id);
    expect(selectMegamenuL1Roots(source).map((c) => c.id)).toEqual([4, 9]);
    expect(source.map((c) => c.id)).toEqual(original);
  });
});
