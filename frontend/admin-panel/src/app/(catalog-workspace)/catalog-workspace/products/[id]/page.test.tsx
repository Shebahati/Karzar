import type { ComponentProps } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ProductPage from "./page";

const { get, patch, remove, route } = vi.hoisted(() => ({
  get: vi.fn(), patch: vi.fn(), remove: vi.fn(), route: { id: "42" },
}));
vi.mock("@/lib/api-client", () => ({ apiClient: { get, patch, delete: remove } }));
vi.mock("@/config/env", () => ({ env: { USE_MOCK: false, BACKEND_MEDIA_ORIGIN: "https://api.example.com" } }));
vi.mock("next/navigation", () => ({ useParams: () => route }));
vi.mock("next/link", () => ({
  default: (props: ComponentProps<"a">) => <a {...props} />,
}));

const path = "/admin/catalog-content/products/42";
const product = {
  id: 42, sku: "TEST-42", name: "Caliper", description: "Existing", short_description: null,
  meta_title: null, meta_description: null, warranty_text: null, pdf_catalog_url: null,
  technical_specs: { range: "0-150", diameter_mm: 12 },
  base_price: "PRIVATE_PRICE", stock_quantity: 90, public_price: "PRIVATE_PUBLIC_PRICE",
};
const image = { id: 7, url: "https://example.com/image.jpg", is_primary: true, image_role: "exact_model", display_order: 0 };

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  get.mockImplementation(async (url: string) => {
    if (url === path) return { data: product };
    if (url === path + "/images") return { data: { product_id: 42, images: [image] } };
    throw new Error("Unexpected route");
  });
  return render(<QueryClientProvider client={client}><ProductPage /></QueryClientProvider>);
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  route.id = "42";
});

describe("catalog product editor page", () => {
  it("saves only changed content and preserves a numerical technical value", async () => {
    patch.mockResolvedValue({ data: { ...product, name: "Updated", technical_specs: { ...product.technical_specs, diameter_mm: 13.5 } } });
    mount();
    const name = await screen.findByLabelText("نام محصول");
    expect(screen.queryByText("PRIVATE_PRICE")).toBeNull();
    expect(screen.queryByText("PRIVATE_PUBLIC_PRICE")).toBeNull();
    expect(screen.queryByLabelText("قیمت")).toBeNull();
    expect(screen.queryByLabelText("موجودی")).toBeNull();

    fireEvent.change(name, { target: { value: "Updated" } });
    fireEvent.change(screen.getByLabelText("قطر (میلی‌متر)"), { target: { value: "13.5" } });
    fireEvent.click(screen.getByRole("button", { name: "ذخیره محتوا" }));
    await waitFor(() => {
      expect(patch).toHaveBeenCalledWith(path, { name: "Updated", technical_specs: { diameter_mm: 13.5 } });
    });
    expect(await screen.findByText("تغییرات محتوا ذخیره شد.")).toBeTruthy();
    expect(patch).toHaveBeenCalledTimes(1);
  });

  it("keeps the existing description identifiable by its exact accessible name", async () => {
    mount();
    const description = await screen.findByRole("textbox", { name: "توضیحات", exact: true }) as HTMLTextAreaElement;
    expect(description.value).toBe("Existing");
    fireEvent.change(description, { target: { value: "Revised" } });
    expect(screen.getByRole("textbox", { name: "توضیحات", exact: true })).toBe(description);
    expect(description.value).toBe("Revised");
  });

  it("requires explicit image-only deletion confirmation", async () => {
    remove.mockResolvedValue({ data: { product_id: 42, images: [] } });
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "حذف تصویر" }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "تأیید حذف تصویر" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(path + "/images/7"));
    expect(await screen.findByText("تصویری ثبت نشده است.")).toBeTruthy();
    expect(remove).toHaveBeenCalledTimes(1);
  });

  it("rejects malformed route IDs before making requests", () => {
    route.id = "orders";
    mount();
    expect(screen.getByRole("alert").textContent).toContain("شناسه محصول معتبر نیست");
    expect(get).not.toHaveBeenCalled();
  });
});
