import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { ProductSummary } from "@/types/product";
import { ProductCarousel } from "@/components/home/product-carousel";

vi.mock("@/components/product/product-card", () => ({
  ProductCard: ({ product }: { product: ProductSummary }) => (
    <span data-product-id={product.id} />
  ),
  ProductCardSkeleton: () => null,
}));
vi.mock("@/components/ui/auto-carousel", () => ({
  AutoCarousel: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock("@/lib/product-image", () => ({
  hasPublicProductImage: (product: ProductSummary) => product.id !== 2,
}));

const products = [{ id: 1 }, { id: 2 }, { id: 1 }, { id: 3 }] as ProductSummary[];

describe("related product carousel", () => {
  it("renders each API product once in API order, including imageless products", () => {
    const html = renderToStaticMarkup(
      <ProductCarousel products={products} repeatProducts={false} />,
    );
    expect([...html.matchAll(/data-product-id="(\d+)"/g)].map((match) => match[1]))
      .toEqual(["1", "2", "3"]);
  });

  it("preserves homepage image filtering and looping by default", () => {
    const html = renderToStaticMarkup(<ProductCarousel products={products.slice(0, 2)} />);
    expect([...html.matchAll(/data-product-id="(\d+)"/g)].map((match) => match[1]))
      .toEqual(["1", "1", "1"]);
  });
});
