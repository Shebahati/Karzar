import { createRoot, type Root } from "react-dom/client";
import { act, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProductCard } from "@/components/product/product-card";
import { productPhotoContainClassName } from "@/lib/product-image-presentation";
import type { ProductSummary } from "@/types/product";

vi.mock("@/components/ui/safe-image", () => ({
  SafeImage: ({
    className,
    alt,
  }: {
    className?: string;
    alt?: string;
  }) => <img data-testid="safe-image" className={className} alt={alt} />,
}));

vi.mock("next/link", () => ({
  default: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
}));

vi.mock("@/components/product/card-add-to-cart-cta", () => ({
  CardAddToCartCta: () => null,
}));

vi.mock("@/store/cart-store", () => ({
  useCartStore: (selector: (s: { addToQuote: () => void }) => unknown) =>
    selector({ addToQuote: vi.fn() }),
}));

vi.mock("@/lib/use-motion-safe", () => ({
  useCanHover: () => false,
}));

const product: ProductSummary = {
  id: 1,
  name: "Calipers",
  slug: "calipers",
  sku: "CAL-1",
  base_price: "1000000",
  stock_status: "موجود",
  availability: true,
  is_original: true,
  thumbnail: "https://api.karzartools.com/static/uploads/products/1/a.jpg",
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

describe("ProductCard image presentation", () => {
  it("renders product photo with contain-based classes (no hover scale crop)", () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);

    act(() => {
      root!.render(<ProductCard product={product} />);
    });

    const img = container.querySelector('[data-testid="safe-image"]');
    expect(img).not.toBeNull();
    expect(img!.className).toContain("object-contain");
    expect(img!.className).not.toContain("object-cover");
    expect(img!.className).not.toContain("scale-[1.07]");
    expect(img!.className).toContain(productPhotoContainClassName.split(" ")[0]);
  });
});
