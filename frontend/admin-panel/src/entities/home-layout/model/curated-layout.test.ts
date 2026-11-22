import { describe, expect, it } from "vitest";
import { createDefaultHomeLayoutPack, normalizeHomeLayoutPack, validateHomeLayoutPack } from "./defaults";

describe("published manual homepage product mode", () => {
  it("keeps the old category carousel contract for legacy v1 packs", () => {
    const pack = normalizeHomeLayoutPack({ version: 1, publishedAt: "2026-11-18T00:00:00Z",
      sections: [{ id: "legacy", type: "category_carousel", enabled: true, title: "دستگاه‌ها",
        categoryId: 121, categorySlug: "dastgah-sanati" }] });
    expect(validateHomeLayoutPack(pack)).toEqual([]);
    const item = pack.sections.find((s) => s.id === "legacy");
    if (item?.type === "category_carousel") expect(item.selectionMode).toBeUndefined();
  });

  it("accepts a curated carousel without a category ID or slug", () => {
    const pack = createDefaultHomeLayoutPack();
    pack.sections.push({ id: "curated", type: "category_carousel", enabled: true,
      title: "ابزارهای منتخب", categoryId: 0, selectionMode: "manual", productIds: [2, 1], limit: 12 });
    expect(validateHomeLayoutPack(pack)).toEqual([]);
    const restored = normalizeHomeLayoutPack(JSON.parse(JSON.stringify(pack)));
    const item = restored.sections.find((s) => s.id === "curated");
    if (item?.type === "category_carousel") expect(item.productIds).toEqual([2, 1]);
  });

  it("rejects empty, repeated or invalid manually published IDs", () => {
    const pack = createDefaultHomeLayoutPack();
    pack.sections.push({ id: "manual", type: "category_carousel", enabled: true,
      title: "آزمایش", categoryId: 0, selectionMode: "manual", productIds: [] });
    expect(validateHomeLayoutPack(pack)).toHaveLength(1);
    const section = pack.sections.find((s) => s.id === "manual");
    if (section?.type !== "category_carousel") throw new Error("missing");
    section.productIds = [4, 4];
    expect(validateHomeLayoutPack(pack)).toHaveLength(1);
    section.productIds = [4, 5];
    expect(validateHomeLayoutPack(pack)).toEqual([]);
  });
});
