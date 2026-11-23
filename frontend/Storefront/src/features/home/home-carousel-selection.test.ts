import { describe, expect, it } from "vitest";
import { homeCarouselCandidateLimit, selectVisibleHomeCarouselProducts } from "./home-carousel-selection";
import type { ProductSummary } from "@/types/product";

function sample(id: number, image: string | null, available = true): ProductSummary {
  return {
    id, sku: `CAT-${id}`, name: `محصول ${id}`, slug: `item-${id}`,
    thumbnail: image, images: [], base_price: "150000", original_price: null,
    stock_status: available ? "موجود" : "ناموجود",
    availability: available, is_original: true, category: null, brand: null,
  };
}

describe("homepage category product pool", () => {
  it("looks beyond the first 12 products without fetching unbounded pages", () => {
    expect(homeCarouselCandidateLimit(12)).toBe(48);
    expect(homeCarouselCandidateLimit(48)).toBe(96);
    expect(homeCarouselCandidateLimit(1)).toBe(48);
    expect(homeCarouselCandidateLimit(Number.NaN)).toBe(48);
  });

  it("skips image-less products in the initial page and chooses valid later products", () => {
    const pool = [
      ...Array.from({ length: 12 }, (_, i) => sample(i + 1, null)),
      sample(13, "/static/uploads/products/13.jpg"),
      sample(14, "/static/uploads/products/14.jpg"),
    ];
    expect(selectVisibleHomeCarouselProducts(pool, 12).map((p) => p.id)).toEqual([13, 14]);
  });

  it("never promotes inactive/placeholder image products", () => {
    const pool = [
      sample(1, "/images/placeholders/karzar-editorial.svg"),
      sample(2, "/static/uploads/products/2.jpg", false),
      sample(3, "/static/uploads/products/3.jpg"),
    ];
    expect(selectVisibleHomeCarouselProducts(pool, 12).map((p) => p.id)).toEqual([3]);
  });

  it("honors display limit even after overfetch", () => {
    const pool = Array.from({ length: 48 }, (_, i) => sample(i + 1, "/static/uploads/p.jpg"));
    expect(selectVisibleHomeCarouselProducts(pool, 5).map((p) => p.id)).toEqual([1, 2, 3, 4, 5]);
  });
});
