import { describe, expect, it } from "vitest";
import { resolveCarouselCategory } from "./resolve-carousel-category";
import type { CategoryTreeNode } from "@/types/category";
import type { CategoryCarouselSection } from "@/types/home-layout";

const tree = [
  {
    id: 9, name: "دستگاه‌های صنعتی", slug: "دستگاه‌های-صنعتی",
    parent_id: null, subcategories: [
      { id: 121, name: "دستگاه ابزار تیزکن", slug: "دستگاه-ابزار-تیزکن",
        parent_id: 9, subcategories: [], product_count: 3 },
    ], product_count: 40,
  },
] satisfies CategoryTreeNode[];

function carousel(patch: Partial<CategoryCarouselSection>): CategoryCarouselSection {
  return {
    id: "carousel-industrial",
    type: "category_carousel",
    enabled: true,
    title: "دستگاه‌های صنعتی",
    categoryId: 0,
    categorySlug: "dastgah-sanati",
    ...patch,
  };
}

describe("strict category carousel resolution", () => {
  it("resolves explicit ID even when its title is broader than its category", () => {
    expect(resolveCarouselCategory(tree, carousel({ categoryId: 121 }))?.id).toBe(121);
  });
  it("does not fall back to the industrial root if an explicit published ID is stale", () => {
    expect(resolveCarouselCategory(tree, carousel({ categoryId: 999 }))).toBeUndefined();
  });
  it("uses one legacy canonical name when no ID is published", () => {
    expect(resolveCarouselCategory(tree, carousel({ categoryId: 0 }))?.id).toBe(9);
  });
  it("does not resolve arbitrary display titles as category identities", () => {
    expect(resolveCarouselCategory(tree, carousel({
      categoryId: 0, categorySlug: "unknown-category", title: "دستگاه‌های صنعتی",
    }))).toBeUndefined();
  });
  it("requires a unique name match for legacy aliases", () => {
    const ambiguous = [...tree, {
      id: 999, name: "دستگاه‌های صنعتی", slug: "industrial-other",
      parent_id: null, subcategories: [], product_count: 1,
    }] satisfies CategoryTreeNode[];
    expect(resolveCarouselCategory(ambiguous, carousel({ categoryId: 0 }))).toBeUndefined();
  });
});
