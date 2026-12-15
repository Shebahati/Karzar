import { readFileSync } from "node:fs";
import { QueryClient, QueryClientProvider, HydrationBoundary, dehydrate } from "@tanstack/react-query";
import { catalogKeys } from "@/features/catalog/keys";
import { RelatedProducts } from "@/components/product/related-products";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { ProductSummary } from "@/types/product";
import { ProductCarousel } from "@/components/home/product-carousel";

vi.mock("@/components/product/product-card", () => ({
  ProductCard: ({ product }: { product: ProductSummary }) => (
    <a data-product-id={product.id} href={`/product/${product.id}`}>Product</a>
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

describe("related products SSR hydration", () => {
  function renderRelated(data?: ProductSummary[]) {
    const server = new QueryClient();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    if (data !== undefined) server.setQueryData(catalogKeys.related(42), data);
    return renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <HydrationBoundary state={dehydrate(server)}>
          <RelatedProducts productId={42} />
        </HydrationBoundary>
      </QueryClientProvider>,
    );
  }

  it("renders hydrated related card anchors without client effects", () => {
    const html = renderRelated(products);
    expect(html).toContain('href="/product/1"');
    expect(html).toContain('href="/product/2"');
    expect(html).toContain('href="/product/3"');
  });

  it("renders no related cards for an empty response or missing seed", () => {
    expect(renderRelated([])).not.toContain("data-product-id");
    expect(renderRelated()).not.toContain("data-product-id");
  });

  it("keeps PDP prefetch and server-renderable import wired", () => {
    const page = readFileSync("src/app/product/[slug]/page.tsx", "utf8");
    const view = readFileSync("src/components/product/product-detail-view.tsx", "utf8");
    expect(page).toContain("queryKey: catalogKeys.related(product.id)");
    expect(page).toContain("catalogService.getRelatedProducts(product.id)");
    expect(view).toContain('import { RelatedProducts } from "@/components/product/related-products"');
    expect(view).not.toMatch(/const RelatedProducts = dynamic/);
  });
});
