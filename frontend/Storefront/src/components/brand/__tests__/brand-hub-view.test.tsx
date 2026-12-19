import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { BrandHubView } from "@/components/brand/brand-hub-view";
import type { Brand } from "@/types/category";

vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));
vi.mock("react-iconly", () => ({ ChevronLeft: () => null }));
vi.mock("@/components/catalog/catalog-view", () => ({
  CatalogView: ({ lockedBrandId }: { lockedBrandId: number }) => (
    <section data-brand-id={lockedBrandId}>Catalog grid</section>
  ),
}));

const description = "BRAND_SEO_ONLY_DESCRIPTION_SENTINEL";
const brand: Brand = {
  id: 101,
  name: "برند آزمایشی",
  slug: "example-brand",
  country: "کشور آزمایشی",
  logo_url: "/images/example-brand.png",
  product_count: 7,
  meta_title: "BRAND_SEO_ONLY_TITLE_SENTINEL",
  meta_description: description,
};

describe("brand hub customer-facing content", () => {
  it("omits SEO metadata from initial rendered markup and keeps the existing hub", () => {
    const html = renderToStaticMarkup(<BrandHubView brand={brand} />);
    expect(html).not.toContain(description);
    expect(html).not.toContain(brand.meta_title);
    expect(html).toMatch(/<h1[^>]*>برند آزمایشی<\/h1>/);
    expect(html).toContain(brand.country);
    expect(html).toContain(brand.logo_url);
    expect(html).toContain("محصول این برند");
    expect(html).toContain('href="/catalog"');
    expect(html).toContain('data-brand-id="101"');
  });

  it("renders an intact hub without generating an intro from missing metadata", () => {
    const html = renderToStaticMarkup(
      <BrandHubView brand={{ ...brand, meta_title: null, meta_description: null }} />,
    );
    expect(html).not.toContain("محصولات برند");
    expect(html).not.toContain("معرفی برند");
    expect(html).toMatch(/<h1[^>]*>برند آزمایشی<\/h1>/);
    expect(html).toContain('data-brand-id="101"');
  });
});
