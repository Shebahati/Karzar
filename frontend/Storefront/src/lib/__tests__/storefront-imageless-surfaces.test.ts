import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  catalogPageGridProducts,
  catalogPageProductCount,
} from "@/lib/catalog-plp-display";

describe("storefront imageless surfaces", () => {
  it("PLP grid does not drop imageless API rows", () => {
    const page = catalogPageGridProducts([
      {
        id: 1,
        name: "No image",
        slug: "no-image",
        sku: "N-1",
        base_price: "1000",
        stock_status: "موجود",
        availability: true,
        is_original: true,
        thumbnail: null,
        category: null,
        brand: null,
      },
    ]);
    expect(catalogPageProductCount(page)).toBe(1);
  });

  it("product carousel source does not filter with hasPublicProductImage", () => {
    const carouselPath = path.join(
      path.dirname(fileURLToPath(import.meta.url)),
      "..",
      "..",
      "components",
      "home",
      "product-carousel.tsx",
    );
    const src = readFileSync(carouselPath, "utf8");
    expect(src).not.toContain("filter(hasPublicProductImage)");
    expect(src).not.toMatch(/hasPublicProductImage/);
  });
});
