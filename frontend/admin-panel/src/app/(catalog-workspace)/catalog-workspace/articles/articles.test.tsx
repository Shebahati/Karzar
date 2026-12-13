import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ArticlesPage from "./page";

const { get, post, patch } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/lib/api-client", () => ({ apiClient: { get, post, patch } }));
vi.mock("@/config/env", () => ({ env: { USE_MOCK: false } }));
const base = "/admin/catalog-content/articles";
const draft = { id: 1, slug: "draft-one", title: "Old title", excerpt: "Old summary", reading_minutes: 5, is_published: false, blocks_editable: true, blocks: [{ type: "paragraph", text: "Old text" }] };
function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  render(<QueryClientProvider client={client}><ArticlesPage /></QueryClientProvider>);
}
afterEach(() => { cleanup(); get.mockReset(); post.mockReset(); patch.mockReset(); });

describe("draft article workspace", () => {
  it.each([false, true])("changes only title and preserves blocks (legacy=%s)", async (legacy) => {
    const current = legacy ? { ...draft, blocks: null, blocks_editable: false } : draft;
    get.mockImplementation(async (path: string) => ({ data: path === base ? { items: [current], total: 1, skip: 0, limit: 20 } : current }));
    patch.mockResolvedValue({ data: { ...current, title: "New title" } });
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Old title" }));
    const title = await screen.findByLabelText("عنوان مقاله");
    if (legacy) {
      expect(screen.queryByRole("button", { name: "افزودن پاراگراف" })).toBeNull();
      expect(screen.getByText(/ساختار قدیمی/)).toBeTruthy();
    }
    expect(screen.queryByRole("button", { name: "انتشار" })).toBeNull();
    expect(screen.queryByRole("button", { name: "حذف مقاله" })).toBeNull();
    fireEvent.change(title, { target: { value: "New title" } });
    fireEvent.click(screen.getByRole("button", { name: "ذخیره پیش‌نویس" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(base + "/1", { title: "New title" }));
    expect(await screen.findByText("پیش‌نویس ذخیره شد.")).toBeTruthy();
    expect(get.mock.calls.every(([path]) => path === base || path === base + "/1")).toBe(true);
  });

  it("creates a draft without publication or relationship fields", async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, skip: 0, limit: 20 } });
    post.mockResolvedValue({ data: { ...draft, blocks: [] } });
    renderPage();
    await screen.findByText("پیش‌نویسی یافت نشد.");
    fireEvent.click(screen.getByRole("button", { name: "پیش‌نویس جدید" }));
    fireEvent.change(screen.getByLabelText("نامک مقاله"), { target: { value: "draft-one" } });
    fireEvent.change(screen.getByLabelText("عنوان مقاله"), { target: { value: "Old title" } });
    fireEvent.change(screen.getByLabelText("خلاصه مقاله"), { target: { value: "Old summary" } });
    fireEvent.click(screen.getByRole("button", { name: "ذخیره پیش‌نویس" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(base, { slug: "draft-one", title: "Old title", excerpt: "Old summary", reading_minutes: 5, blocks: [] }));
    expect(await screen.findByText("پیش‌نویس ذخیره شد.")).toBeTruthy();
    expect((screen.getByLabelText("نامک مقاله") as HTMLInputElement).readOnly).toBe(true);
  });
});
