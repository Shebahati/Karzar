import { createRoot, type Root } from "react-dom/client";
import { act, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProductGallery } from "@/components/product/product-gallery";
import { productPhotoContainClassName, productPhotoMediaSurfaceClassName } from "@/lib/product-image-presentation";

vi.mock("@/lib/image-remote-patterns", () => ({
  toSafeNextImageSrc: (url: string) => url,
}));

vi.mock("@/components/ui/safe-image", () => ({
  SafeImage: ({
    className,
    alt,
  }: {
    className?: string;
    alt?: string;
  }) => <img data-testid="gallery-image" className={className} alt={alt} />,
}));

vi.mock("framer-motion", async () => {
  const React = await import("react");
  return {
    AnimatePresence: ({ children }: { children?: ReactNode }) => (
      <>{children}</>
    ),
    motion: {
      div: ({
        children,
        className,
        style,
        ...rest
      }: React.HTMLAttributes<HTMLDivElement>) => (
        <div className={className} style={style} data-motion {...rest}>
          {children}
        </div>
      ),
    },
    useReducedMotion: () => true,
  };
});

vi.mock("@/lib/use-focus-trap", () => ({
  useFocusTrap: () => {},
}));

const images = [
  {
    id: 10,
    url: "https://api.karzartools.com/static/uploads/products/1/wide.jpg",
    is_primary: true,
    sort_order: 0,
  },
];

let root: Root | null = null;

afterEach(() => {
  act(() => {
    root?.unmount();
  });
  root = null;
  document.body.innerHTML = "";
});

describe("ProductGallery image presentation", () => {
  beforeEach(() => {
    vi.stubGlobal("matchMedia", (query: string) => {
      const mql = {
        matches: query.includes("hover: hover"),
        media: query,
        onchange: null,
        addEventListener: () => {},
        removeEventListener: () => {},
        addListener: () => {},
        removeListener: () => {},
        dispatchEvent: () => true,
      };
      return mql as MediaQueryList;
    });
  });

  it("shows full product with contain on the PDP stage (no hover zoom transform)", () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);

    act(() => {
      root!.render(<ProductGallery images={images} alt="Micrometer" />);
    });

    const stage = container.querySelector('[role="button"]');
    expect(stage).not.toBeNull();
    expect(stage!.className).toContain(productPhotoMediaSurfaceClassName);
    expect(stage!.className).not.toContain("muted/40");

    const img = container.querySelector('[data-testid="gallery-image"]');
    expect(img!.className).toContain("object-contain");
    expect(img!.className).not.toContain("object-cover");

    act(() => {
      stage!.dispatchEvent(new MouseEvent("mouseenter", { bubbles: true }));
      stage!.dispatchEvent(
        new MouseEvent("mousemove", { bubbles: true, clientX: 40, clientY: 40 }),
      );
    });

    const scaled = container.querySelector('[style*="scale(1.9)"]');
    expect(scaled).toBeNull();

    const motionLayers = container.querySelectorAll("[data-motion]");
    for (const layer of motionLayers) {
      const el = layer as HTMLElement;
      expect(el.style.transform || "").not.toContain("1.9");
    }

    expect(img!.className).toContain(
      productPhotoContainClassName.split(" ")[0],
    );
  });
});
