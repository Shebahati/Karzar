import { afterEach, describe, expect, it, vi } from "vitest";
import { catalogArticles, type ArticlePatch } from "./catalog-articles";

const { get, post, patch } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/lib/api-client", () => ({ apiClient: { get, post, patch } }));
const base = "/admin/catalog-content/articles";
const draft = { id: 1, slug: "draft-one", title: "Title", excerpt: "Summary", reading_minutes: 5, is_published: false, blocks_editable: true, blocks: [{ type: "paragraph", text: "Text" }] };
afterEach(() => { get.mockReset(); post.mockReset(); patch.mockReset(); });

describe("restricted draft article service", () => {
  it("uses restricted list and detail and strips extra response fields", async () => {
    get.mockResolvedValueOnce({ data: { items: [{ ...draft, author: "private" }], total: 1, skip: 0, limit: 20 } });
    expect((await catalogArticles.list(0)).items).toEqual([draft]);
    expect(get).toHaveBeenCalledWith(base, { params: { skip: 0, limit: 20 } });
    get.mockResolvedValueOnce({ data: draft });
    expect(await catalogArticles.read(1)).toEqual(draft);
    expect(get).toHaveBeenCalledWith(base + "/1");
  });
  it("creates and patches only permitted fields", async () => {
    const payload = { slug: "draft-one", title: "Title", excerpt: "Summary", reading_minutes: 5, blocks: [{ type: "paragraph" as const, text: "Text" }] };
    post.mockResolvedValue({ data: draft });
    await catalogArticles.create(payload);
    expect(post).toHaveBeenCalledWith(base, payload);
    patch.mockResolvedValue({ data: draft });
    await catalogArticles.patch(1, { title: "Title" });
    expect(patch).toHaveBeenCalledWith(base + "/1", { title: "Title" });
  });
  it.each([
    { is_published: true }, { published_at: "2026-01-01" }, { slug: "new-slug" }, { author_id: 1 }, { tags: ["tag"] }, { related_products: [1] },
    { blocks: [{ type: "html", text: "test" }] }, { blocks: [{ type: "paragraph", text: "test", html: "test" }] }, { blocks: null }, {},
  ])("rejects forbidden payload %j before a request", async (payload) => {
    await expect(catalogArticles.patch(1, payload as unknown as ArticlePatch)).rejects.toThrow();
    expect(patch).not.toHaveBeenCalled();
  });
  it("rejects published or wrong-id data and allows legacy locked content", async () => {
    get.mockResolvedValueOnce({ data: { ...draft, is_published: true } });
    await expect(catalogArticles.read(1)).rejects.toThrow();
    get.mockResolvedValueOnce({ data: { ...draft, id: 2 } });
    await expect(catalogArticles.read(1)).rejects.toThrow();
    get.mockResolvedValueOnce({ data: { ...draft, blocks: null, blocks_editable: false } });
    expect((await catalogArticles.read(1)).blocks).toBeNull();
  });
});
