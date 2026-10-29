import { createRoot, type Root } from "react-dom/client";
import { act, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProductCarousel } from "@/components/home/product-carousel";
import type { ProductSummary } from "@/types/product";

vi.mock("@/components/ui/auto-carousel", () => ({
  AutoCarousel: ({ children }: { children?: ReactNode }) => (
    <div data-testid="auto-carousel">{children}</div>
  ),
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
  }: {
    href: string;
    children?: ReactNode;
  }) => <a href={href}>{children}</a>,
}));

vi.mock("@/components/product/card-add-to-cart-cta", () => ({
  CardAddToCartCta: () => null,
}));

const imagelessProduct: ProductSummary = {
  id: 9001,
  name: "Imageless fixture",
  slug: "imageless-fixture",
  sku: "IMG-0",
  base_price: "1500000",
  stock_status: "موجود",
  availability: true,
  is_original: true,
  thumbnail: null,
  category: null,
  brand: null,
};

let root: Root | null = null;

afterEach(() => {
  act(() => {
    root?.unmount();
  });
  root = null;
  document.body.innerHTML = "";
});

describe("ProductCarousel imageless listing", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "matchMedia",
      (query: string) => ({
        matches: false,
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
        addListener: () => {},
        removeListener: () => {},
        dispatchEvent: () => true,
      }),
    );
  });

  it("renders an active product without a public image", () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);

    act(() => {
      root!.render(<ProductCarousel products={[imagelessProduct]} />);
    });

    expect(container.textContent).toContain("Imageless fixture");
    expect(container.querySelector('[href="/product/imageless-fixture"]')).not.toBeNull();
  });
});
