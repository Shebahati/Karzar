import type { ComponentProps, ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CatalogWorkspaceShell } from "@/components/catalog-workspace/workspace-shell";
import { catalogWorkspaceService } from "@/services/catalog-workspace";
import Dashboard from "./page";
import Products from "./products/page";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));

vi.mock("@/lib/api-client", () => ({ apiClient: { get } }));
vi.mock("@/config/env", () => ({ env: { USE_MOCK: false } }));
vi.mock("@/hooks/use-logout", () => ({ useLogout: () => vi.fn() }));
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
vi.mock("next/navigation", () => ({ usePathname: () => "/catalog-workspace" }));
vi.mock("next/link", () => ({
  default: (props: ComponentProps<"a">) => <a {...props} />,
}));

function renderWorkspace(child: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <CatalogWorkspaceShell>{child}</CatalogWorkspaceShell>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  get.mockReset();
});

const statistics = {
  total_products: 20,
  active_products: 12,
  inactive_products: 8,
  products_with_image: 10,
  products_without_image: 10,
  products_without_description: 9,
  categories_with_products: 4,
  brands_with_products: 2,
};

describe("isolated catalog workspace", () => {
  it("uses only the nonfinancial stats endpoint and shows only restricted navigation", async () => {
    get.mockResolvedValue({ data: { ...statistics, revenue: "PRIVATE_REVENUE" } });
    renderWorkspace(<Dashboard />);

    expect(await screen.findByText("کل محصولات حذف‌نشده")).toBeTruthy();
    expect(screen.getByText((20).toLocaleString("fa-IR"))).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledWith("/admin/catalog-content/statistics");
    expect(screen.queryByText("PRIVATE_REVENUE")).toBeNull();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "/catalog-workspace",
      "/catalog-workspace/products",
      "/catalog-workspace/articles",
    ]);
    expect(screen.queryByText("سفارش‌ها")).toBeNull();
    expect(screen.queryByText("سبدهای رها شده")).toBeNull();
  });

  it("searches and paginates only the restricted product endpoint, stripping extra fields", async () => {
    get.mockResolvedValue({
      data: {
        items: [{
          id: 1, name: "Test caliper", sku: "CAL-1", is_active: true,
          public_price: "PRIVATE_PRICE", stock_quantity: "PRIVATE_STOCK",
        }],
        total: 26, skip: 0, limit: 25,
      },
    });
    renderWorkspace(<Products />);

    expect(await screen.findByText("Test caliper")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/admin/catalog-content/products", { params: { skip: 0, limit: 25 } });
    expect(screen.queryByText("PRIVATE_PRICE")).toBeNull();
    expect(screen.queryByText("PRIVATE_STOCK")).toBeNull();

    fireEvent.change(screen.getByLabelText("جستجوی نام یا SKU"), { target: { value: "CAL" } });
    fireEvent.click(screen.getByRole("button", { name: "جستجو" }));
    await waitFor(() => {
      expect(get).toHaveBeenCalledWith("/admin/catalog-content/products", {
        params: { skip: 0, limit: 25, search: "CAL" },
      });
    });
    await waitFor(() => expect((screen.getByRole("button", { name: "بعدی" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "بعدی" }));
    await waitFor(() => {
      expect(get).toHaveBeenCalledWith("/admin/catalog-content/products", {
        params: { skip: 25, limit: 25, search: "CAL" },
      });
    });
    expect(get.mock.calls.every(([path]) => path === "/admin/catalog-content/products")).toBe(true);
  });

  it("rejects malformed responses rather than falling back to privileged endpoints", async () => {
    get.mockResolvedValue({ data: { total_products: 2, revenue: "PRIVATE" } });
    await expect(catalogWorkspaceService.statistics()).rejects.toThrow();
    expect(get).toHaveBeenCalledWith("/admin/catalog-content/statistics");
  });

  it("shows a safe error instead of financial or raw error data", async () => {
    get.mockRejectedValue(new Error("PRIVATE_ERROR"));
    renderWorkspace(<Dashboard />);
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("PRIVATE_ERROR")).toBeNull();
  });
});
