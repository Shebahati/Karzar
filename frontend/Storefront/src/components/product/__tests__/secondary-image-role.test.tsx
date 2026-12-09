import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { OrderSummary } from "@/components/checkout/order-summary";
import { MostViewedYesterdaySection } from "@/components/home/most-viewed-yesterday-section";
import { toCartProductSummary } from "@/components/product/use-product-cart-qty";
import { pendingInquiryToCartLines } from "@/lib/inquiry-pending";
import { FAMILY_IMAGE_CAPTION } from "@/lib/product-image";
import type { ProductSummary } from "@/types/product";

vi.mock("@/lib/image-remote-patterns", () => ({
  toSafeNextImageSrc: (url: string | null) => url,
}));

vi.mock("@/components/ui/safe-image", () => ({
  SafeImage: ({ alt }: { alt?: string }) => <img alt={alt} />,
}));

const product: ProductSummary = {
  id: 1,
  sku: "AST-TEST",
  name: "AST test product",
  thumbnail: "https://api.karzartools.com/static/uploads/products/1/test.webp",
  thumbnail_image_role: "family_representative",
  base_price: "100000",
  stock_status: "موجود",
  availability: true,
  is_original: true,
  category: null,
  brand: null,
};

describe("secondary image-role protection", () => {
  it("preserves the role in cart and inquiry summaries", () => {
    expect(toCartProductSummary(product).thumbnail_image_role)
      .toBe("family_representative");

    const lines = pendingInquiryToCartLines({
      phone: "09000000000",
      full_name: "Test",
      tracking_code: "TEST",
      created_at: "2026-12-05",
      lines: [{ product_id: 1, quantity: 2 }],
    }, [product]);

    expect(lines[0].product.thumbnail_image_role)
      .toBe("family_representative");
  });

  it("discloses family images during checkout", () => {
    const html = renderToStaticMarkup(
      <OrderSummary
        lines={[{ product, quantity: 1 }]}
        isInquiry={false}
      />
    );

    expect(html).toContain(FAMILY_IMAGE_CAPTION);
    expect(html).toContain("تصویر نمونه خانواده — AST test product");
  });

  it.each(["exact_model", "legacy_unknown"] as const)(
    "preserves checkout display for %s",
    (role) => {
      const html = renderToStaticMarkup(
        <OrderSummary
          lines={[{
            product: { ...product, thumbnail_image_role: role },
            quantity: 1,
          }]}
          isInquiry={false}
        />
      );

      expect(html).not.toContain("secondary-family-caption");
    }
  );

  it("discloses family images in the most-viewed rail", () => {
    const html = renderToStaticMarkup(
      <MostViewedYesterdaySection products={[product]} />
    );

    expect(html).toContain("secondary-family-caption");
    expect(html).toContain("تصویر نمونه خانواده محصول");
  });
});
