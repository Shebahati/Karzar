import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ProductCard } from "@/components/product/product-card";
import { ProductGallery } from "@/components/product/product-gallery";
import { cardImageRole, FAMILY_IMAGE_CAPTION, productImageAlt, resolveProductCardImages } from "@/lib/product-image";
import type { ProductSummary } from "@/types/product";

vi.mock("@/lib/image-remote-patterns", () => ({ toSafeNextImageSrc: (url: string | null) => url }));
vi.mock("@/components/ui/safe-image", () => ({
  SafeImage: ({ alt }: { alt?: string }) => <img alt={alt} />,
}));

const url = "https://api.karzartools.com/static/uploads/products/1/real.webp";
const product: ProductSummary = {
  id: 1, sku: "A1", name: "AST sample", thumbnail: url,
  base_price: "10000", stock_status: "موجود", availability: true,
  is_original: true, category: null, brand: null,
};

describe("reviewed image-role disclosure", () => {
  it("keeps legacy and exact images unchanged", () => {
    expect(productImageAlt("AST sample")).toBe("AST sample");
    expect(productImageAlt("AST sample", "exact_model")).toBe("AST sample");
    expect(renderToStaticMarkup(<ProductCard product={product} />)).not.toContain("representative-card-caption");
    expect(renderToStaticMarkup(<ProductGallery images={[{ id: 1, url, is_primary: true, image_role: "exact_model" }]} alt={product.name} />)).not.toContain("representative-image-caption");
  });
  it("shows representative image disclosure on card and gallery", () => {
    const p: ProductSummary = {...product, thumbnail_image_role: "family_representative"};
    expect(cardImageRole(p, resolveProductCardImages(p)[0])).toBe("family_representative");
    expect(renderToStaticMarkup(<ProductCard product={p} />)).toContain("representative-card-caption");
    const html = renderToStaticMarkup(<ProductGallery images={[{ id: 1, url, is_primary: true, image_role: "family_representative" }]} alt={product.name} />);
    expect(html).toContain(FAMILY_IMAGE_CAPTION);
    expect(html).toContain("تصویر نمونه خانواده — AST sample");
  });
  it("does not assign a different image's role to the thumbnail", () => {
    const p: ProductSummary = {...product, images: [{ id: 2, url: url + "?other", is_primary: false, image_role: "family_representative" }]};
    expect(cardImageRole(p, url)).toBeUndefined();
  });
});
