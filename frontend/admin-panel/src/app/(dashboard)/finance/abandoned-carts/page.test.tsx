import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AbandonedCartsPage from "./page";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));

vi.mock("@/lib/api-client", () => ({
  apiClient: { get },
}));

afterEach(() => {
  cleanup();
  get.mockReset();
});

describe("abandoned carts page", () => {
  it("requests carts inactive for at least one hour by default", async () => {
    get.mockResolvedValue({
      data: { data: [], meta: { total_count: 0 } },
    });
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 0 } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <AbandonedCartsPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(get).toHaveBeenCalledWith("/abandoned-carts", {
        params: { page: 1, page_size: 20, inactive_hours: 1 },
      });
    });
    expect(screen.getByRole("combobox", { name: "دورهٔ عدم فعالیت" }).textContent)
      .toContain("حداقل ۱ ساعت");
    expect(await screen.findByText("سبد رهاشده‌ای یافت نشد.")).toBeTruthy();
  });
});
