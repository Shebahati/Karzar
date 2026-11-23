import { describe, expect, it } from "vitest";
import type { ProductSummary } from "@/types/product";
import { isEligibleHomeCuratedProduct, selectionHasEligibleProducts } from "./home-curated-product-eligibility";

function product(id: number, image: string | null, available = true): ProductSummary {
  return {
    id, sku: `T-${id}`, name: `Test ${id}`, slug: `t-${id}`, thumbnail: image,
    images: [], base_price: "1000", original_price: null, discount_percent: null,
    stock_status: available ? "موجود" : "ناموجود", availability: available,
    is_original: true, category: null, brand: null,
  };
}

describe("manual home carousel publication eligibility", () => {
  it("requires active availability, positive price and a non-placeholder URL", () => {
    expect(isEligibleHomeCuratedProduct(product(1, "/static/uploads/products/1.webp"))).toBe(true);
    expect(isEligibleHomeCuratedProduct(product(1,
      "https://api.karzartools.com/static/uploads/products/1.webp"))).toBe(true);
    expect(isEligibleHomeCuratedProduct(product(1,
      "https://picsum.photos/seed/karzar-admin-1/800/800"))).toBe(false);
    expect(isEligibleHomeCuratedProduct(product(1,
      "https://attacker.example/static/uploads/products/1.webp"))).toBe(false);
    expect(isEligibleHomeCuratedProduct(product(1,
      "https://api.karzartools.com/other-path/1.webp"))).toBe(false);
    expect(isEligibleHomeCuratedProduct(product(1, null))).toBe(false);
    expect(isEligibleHomeCuratedProduct(product(1, "/images/placeholders/fallback.svg"))).toBe(false);
    expect(isEligibleHomeCuratedProduct(product(1, "/static/uploads/1.webp", false))).toBe(false);
    expect(isEligibleHomeCuratedProduct({ ...product(1, "/p.webp"), base_price: "0" })).toBe(false);
  });

  it("rejects missing, repeated, invalid or unavailable chosen IDs", () => {
    const rows = [product(1, "/1.webp"), product(2, "/2.webp")];
    expect(selectionHasEligibleProducts([2, 1], rows)).toBe(true);
    expect(selectionHasEligibleProducts([2, 3], rows)).toBe(false);
    expect(selectionHasEligibleProducts([2, 2], rows)).toBe(false);
    expect(selectionHasEligibleProducts([], rows)).toBe(false);
    expect(selectionHasEligibleProducts([0, 1], rows)).toBe(false);
    expect(selectionHasEligibleProducts([1], [product(1, null)])).toBe(false);
  });
});
