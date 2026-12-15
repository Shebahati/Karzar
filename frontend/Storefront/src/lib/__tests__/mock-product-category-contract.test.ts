import { describe, expect, it } from "vitest";
import { mockApi } from "@/lib/mock-api";

describe("mock product category brief contract", () => {
  it("preserves the assigned canonical category in both PDP lookup paths and summaries", async () => {
    const [bySlug, byId, summaries, categories] = await Promise.all([
      mockApi.getProductBySlug("bsh-gsb-13re"),
      mockApi.getProduct(1),
      mockApi.getProductsByIds([1]),
      mockApi.listCategoriesFlat(),
    ]);

    const category = categories.find((node) => node.id === 1012);
    expect(category?.slug).toBe("drill-adi");
    expect(category?.ancestor_ids.length).toBeGreaterThan(0);

    const expected = {
      id: 1012,
      name: category!.name,
      slug: "drill-adi",
      breadcrumb: category!.breadcrumb,
      ancestor_ids: category!.ancestor_ids,
    };

    // The slug route resolves the PDP; the id route populates the SSR query cache.
    expect(bySlug.category_id).toBe(1012);
    expect(byId.category_id).toBe(1012);
    expect(bySlug.category).toMatchObject(expected);
    expect(byId.category).toMatchObject(expected);
    expect(summaries).toHaveLength(1);
    expect(summaries[0]?.category).toMatchObject(expected);
  });
});
