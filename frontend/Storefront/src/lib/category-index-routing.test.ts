import { describe, expect, it } from "vitest";
import { resolveCategoryIndexEntries } from "@/lib/category-index-routing";
import type { CategoryTreeNode } from "@/types/category";
function node(id: number, name: string, slug: string, product_count: number, subcategories: CategoryTreeNode[] = []): CategoryTreeNode {
  return { id, name, slug, product_count, parent_id: null, subcategories };
}
describe("category index live routing", () => {
  it("uses the nested live Heli-coil route and omits the missing workshop card", () => {
    const child = { ...node(55, "هلی‌کویل", "هلی‌کویل-(helicoil)", 165), parent_id: 6 };
    const taps = node(6, "قلاویز", "قلاویز", 500, [child]);
    const cards = resolveCategoryIndexEntries([taps]);
    expect(cards.map(({ config, live }) => [config.key, live.slug])).toEqual([
      ["taps", "قلاویز"], ["heli-coil", "هلی‌کویل-(helicoil)"],
    ]);
  });
  it("never renders fallback URLs for absent or empty categories", () => {
    expect(resolveCategoryIndexEntries([])).toEqual([]);
    expect(resolveCategoryIndexEntries([node(11, "ابزار کارگاهی", "abzar-kargahi", 0)])).toEqual([]);
  });
  it("keeps actual mock fixture category URLs intact", () => {
    const cards = resolveCategoryIndexEntries([node(9, "هلی کویل", "heli-coil", 10), node(11, "ابزار کارگاهی", "abzar-kargahi", 3)]);
    expect(cards.map(({ live }) => live.slug)).toEqual(["heli-coil","abzar-kargahi"]);
  });
});
