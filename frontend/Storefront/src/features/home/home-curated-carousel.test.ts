import { describe, expect, it } from "vitest";
import type { ProductSummary } from "@/types/product";
import { selectCuratedHomeCarouselProducts } from "./home-carousel-selection";
import { normalizeHomeLayoutPack } from "@/types/home-layout";

function product(id: number, image: string | null, available = true): ProductSummary {
  return {
    id, sku: `CUR-${id}`, slug: `cur-${id}`, name: `Product ${id}`,
    thumbnail: image, images: [], base_price: "1000", stock_status: available ? "موجود" : "ناموجود",
    availability: available, is_original: true, category: null, brand: null,
  };
}

describe("curated homepage carousel", () => {
  it("preserves manual publication order despite shuffled API order", () => {
    const rows = [product(1, "/uploads/1.webp"), product(2, "/uploads/2.webp"), product(3, "/uploads/3.webp")];
    expect(selectCuratedHomeCarouselProducts([3, 1, 2], rows, 2).map((p) => p.id)).toEqual([3, 1]);
  });

  it("rejects missing, unavailable and image-less products without category fallback", () => {
    const rows = [product(1, null), product(2, "/uploads/2.webp", false), product(3, "/uploads/3.webp")];
    expect(selectCuratedHomeCarouselProducts([999, 1, 2, 3], rows, 12).map((p) => p.id)).toEqual([3]);
    expect(selectCuratedHomeCarouselProducts([3], [{ ...rows[2]!, base_price: "0" }], 12)).toEqual([]);
  });

  it("keeps old layout packs in category mode and manual mode explicit", () => {
    const old = normalizeHomeLayoutPack({ version: 1, publishedAt: null, sections: [
      { id: "legacy", type: "category_carousel", enabled: true, title: "اندازه‌گیری",
        categoryId: 0, categorySlug: "andaze-giri" },
    ] });
    const legacy = old.sections.find((s) => s.id === "legacy");
    expect(legacy?.type).toBe("category_carousel");
    if (legacy?.type === "category_carousel") expect(legacy.selectionMode).toBeUndefined();

    const curated = normalizeHomeLayoutPack({ version: 1, publishedAt: null, sections: [
      { id: "manual", type: "category_carousel", enabled: true, title: "آزمایش",
        categoryId: 0, selectionMode: "manual", productIds: [3, 1] },
    ] });
    const manual = curated.sections.find((s) => s.id === "manual");
    expect(manual?.type).toBe("category_carousel");
    if (manual?.type === "category_carousel") expect(manual.productIds).toEqual([3, 1]);
  });

  it("fails closed on malformed ID arrays rather than guessing categories", () => {
    for (const productIds of [[3, 3], [1, -2], Array.from({length: 49}, (_, i) => i + 1), "bad"]) {
      const pack = normalizeHomeLayoutPack({ version: 1, publishedAt: null, sections: [
        { id: "manual", type: "category_carousel", enabled: true, title: "آزمایش",
          categoryId: 9, selectionMode: "manual", productIds },
      ] });
      const manual = pack.sections.find((s) => s.id === "manual");
      if (manual?.type === "category_carousel") expect(manual.productIds).toEqual([]);
    }
  });
});
