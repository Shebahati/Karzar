import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within, cleanup } from "@testing-library/react";
import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ProductSummary } from "@/types/product";
import { HomeCuratedCarouselEditor } from "./home-curated-carousel-editor";

const catalogMocks = vi.hoisted(() => ({
  listProducts: vi.fn(),
}));
vi.mock("@/services/catalog", () => ({
  catalogService: { listProducts: catalogMocks.listProducts },
}));

const selectedMocks = vi.hoisted(() => ({
  useProductsByIds: vi.fn(),
}));
vi.mock("@/features/catalog/queries", () => ({
  useProductsByIds: selectedMocks.useProductsByIds,
}));

function product(id: number, sku: string, image: string | null, available = true): ProductSummary {
  return {
    id, sku, name: `محصول ${sku}`, thumbnail: image, images: [],
    base_price: "1000", original_price: null, discount_percent: null,
    availability: available, stock_status: available ? "موجود" : "ناموجود",
    is_original: true, category: null, brand: null,
  };
}
const goodA = product(101, "SKU-A", "/static/uploads/products/a.webp");
const goodB = product(202, "SKU-B", "/static/uploads/products/b.webp");
const noImage = product(303, "SKU-NOIMAGE", null);
const noStock = product(404, "SKU-NOSTOCK", "/static/uploads/products/s.webp", false);
const rows = [goodA, goodB, noImage, noStock];

function Fixture({ initial = [] }: { initial?: number[] }) {
  const [ids, setIds] = useState(initial);
  return (
    <>
      <output data-testid="curated-order">{ids.join(",")}</output>
      <HomeCuratedCarouselEditor productIds={ids} displayLimit={12} onChange={setIds} />
    </>
  );
}
function renderEditor(initial: number[] = []) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Fixture initial={initial} />
    </QueryClientProvider>,
  );
}

describe("Admin manual carousel picker interactive contract", () => {
  beforeEach(() => {
    cleanup();
    vi.clearAllMocks();
    catalogMocks.listProducts.mockResolvedValue({ data: rows, meta: { total_count: rows.length } });
    selectedMocks.useProductsByIds.mockImplementation((ids: number[]) => ({
      data: rows.filter((p) => ids.includes(p.id)),
      isLoading: false,
      isError: false,
    }));
  });

  it("searches by SKU, refuses unavailable/image-less cards, adds, reorders and removes", async () => {
    renderEditor();
    fireEvent.change(screen.getByRole("textbox", { name: "جست‌وجوی محصولات کروسل" }), {
      target: { value: "SKU" },
    });
    const results = await screen.findByLabelText("نتایج جست‌وجوی کروسل");
    expect(catalogMocks.listProducts).toHaveBeenCalledWith(expect.objectContaining({
      search: "SKU", is_active: true, in_stock: true,
    }));
    const validA = within(results).getByText(/SKU-A/).closest("div");
    const validB = within(results).getByText(/SKU-B/).closest("div");
    const invalidA = within(results).getByText(/SKU-NOIMAGE/).closest("div");
    const invalidB = within(results).getByText(/SKU-NOSTOCK/).closest("div");
    expect(validA && within(validA).getByRole("button", { name: "افزودن" })).toBeTruthy();
    expect((within(invalidA!).getByRole("button", { name: "فاقد شرایط" }) as HTMLButtonElement).disabled).toBe(true);
    expect((within(invalidB!).getByRole("button", { name: "فاقد شرایط" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(within(validA!).getByRole("button", { name: "افزودن" }));
    await waitFor(() => expect(screen.getByTestId("curated-order").textContent).toBe("101"));

    fireEvent.change(screen.getByRole("textbox", { name: "جست‌وجوی محصولات کروسل" }), {
      target: { value: "SKU" },
    });
    const again = await screen.findByLabelText("نتایج جست‌وجوی کروسل");
    const second = within(again).getByText(/SKU-B/).closest("div");
    fireEvent.click(within(second!).getByRole("button", { name: "افزودن" }));
    expect(screen.getByTestId("curated-order").textContent).toBe("101,202");

    fireEvent.click(screen.getAllByRole("button", { name: "بالا" })[1]!);
    expect(screen.getByTestId("curated-order").textContent).toBe("202,101");
    fireEvent.click(screen.getAllByRole("button", { name: "حذف" })[0]!);
    expect(screen.getByTestId("curated-order").textContent).toBe("101");
  });

  it("does not add more than 48 products", async () => {
    renderEditor(Array.from({ length: 48 }, (_, n) => 1000 + n));
    fireEvent.change(screen.getByRole("textbox", { name: "جست‌وجوی محصولات کروسل" }), {
      target: { value: "SKU" },
    });
    const results = await screen.findByLabelText("نتایج جست‌وجوی کروسل");
    const button = within(results).getAllByRole("button", { name: "افزودن" })[0] as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(screen.getByTestId("curated-order").textContent?.split(",")).toHaveLength(48);
  });

  it("shows search errors without introducing phantom selections", async () => {
    catalogMocks.listProducts.mockRejectedValueOnce(new Error("offline"));
    renderEditor();
    fireEvent.change(screen.getByRole("textbox", { name: "جست‌وجوی محصولات کروسل" }), {
      target: { value: "SKU" },
    });
    expect(await screen.findByText("جست‌وجو ناموفق بود؛ دوباره امتحان کنید.")).toBeTruthy();
    expect(screen.getByTestId("curated-order").textContent).toBe("");
  });
});
