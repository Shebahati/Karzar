import { describe, expect, it } from "vitest";
import { countProductsWithDeclaredImages, declaredImageCandidates } from "./home-image-eligibility";
import type { ProductSummary } from "@/types/product";

function product(thumbnail: string | null, images?: ProductSummary["images"]): ProductSummary {
  return { id: 1, sku: "T-1", name: "Test", thumbnail, images,
    base_price: "100", original_price: "200", discount_percent: 50,
    stock_status: "موجود", availability: true, is_original: true,
    category: null, brand: null };
}

describe("homepage image candidate diagnostic", () => {
  it("does not count missing and known placeholder images", () => {
    expect(declaredImageCandidates(product(null))).toEqual([]);
    expect(declaredImageCandidates(product("/images/placeholders/karzar-editorial.svg"))).toEqual([]);
    expect(declaredImageCandidates(product("/images/no-image.png"))).toEqual([]);
  });

  it("counts a declared gallery URL when thumbnail is missing", () => {
    const image = "https://api.karzartools.com/static/uploads/products/123/p.jpg";
    expect(declaredImageCandidates(product(null, [{id: 1, url: image, is_primary: true}])))
      .toEqual([image]);
  });

  it("deduplicates gallery and thumbnail URL candidates", () => {
    const url = "/static/uploads/products/123/p.jpg";
    expect(declaredImageCandidates(product(url, [{id: 1, url, is_primary: true}])))
      .toEqual([url]);
    expect(countProductsWithDeclaredImages([product(null), product(url)])).toBe(1);
  });
});
