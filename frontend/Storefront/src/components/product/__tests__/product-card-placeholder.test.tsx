import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ProductCard } from "@/components/product/product-card";
import type { ProductSummary } from "@/types/product";

const imageless: ProductSummary = {
  id: 1044,
  sku: "1012-0010",
  slug: "1012-0010",
  name: "DASQUA sample",
  thumbnail: null,
  base_price: "30354000",
  stock_status: "موجود",
  availability: true,
  is_original: true,
  category: null,
  brand: { id: 4, name: "DASQUA", slug: "dasqua" },
};

describe("ProductCard missing image", () => {
  it("shows ProductPlaceholder when thumbnail is absent", () => {
    const html = renderToStaticMarkup(<ProductCard product={imageless} />);
    expect(html).toContain('role="img"');
    expect(html).toContain("DASQUA sample");
  });
});
