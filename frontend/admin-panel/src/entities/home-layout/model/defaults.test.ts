import { describe, expect, it } from "vitest";
import {
  BUILTIN_SECTION_LABELS,
  createDefaultHomeLayoutPack,
  normalizeHomeLayoutPack,
  validateHomeLayoutPack,
} from "./defaults";

describe("admin home categories section", () => {
  it("lists an editable category grid disabled by default after PR614", () => {
    expect(BUILTIN_SECTION_LABELS.categories).toBe("دسته‌بندی محصولات");
    const defaultPack = createDefaultHomeLayoutPack();
    expect(defaultPack.sections[0]).toEqual({
      id: "home-categories",
      type: "categories",
      enabled: false,
    });
    expect(validateHomeLayoutPack(defaultPack)).toEqual([]);
  });

  it("upgrades a legacy shared v1 pack without changing the existing section states", () => {
    const pack = normalizeHomeLayoutPack({
      version: 1,
      publishedAt: "2026-11-15T14:48:17.655Z",
      sections: [
        { id: "discounts", type: "discounts", enabled: true },
        { id: "carousel-industrial", type: "category_carousel", enabled: false,
          title: "دستگاه‌های صنعتی", categoryId: 121 },
      ],
    });
    expect(pack.sections.map((s) => s.id)).toEqual([
      "home-categories",
      "discounts",
      "carousel-industrial",
    ]);
    expect(pack.sections[0].enabled).toBe(false);
    expect(pack.sections[2].enabled).toBe(false);
    expect(validateHomeLayoutPack(pack)).toEqual([]);
  });

  it("preserves an intentional admin enable as authoritative", () => {
    const pack = normalizeHomeLayoutPack({
      version: 1,
      publishedAt: "2026-11-22T00:00:00Z",
      sections: [
        { id: "discounts", type: "discounts", enabled: true },
        { id: "home-categories", type: "categories", enabled: true },
      ],
    });
    const categories = pack.sections.filter((s) => s.type === "categories");
    expect(categories).toHaveLength(1);
    expect(categories[0].enabled).toBe(true);
    expect(validateHomeLayoutPack(pack)).toEqual([]);
  });

  it("retains a disabled moved categories section after publication round trip", () => {
    const raw = {
      version: 1,
      publishedAt: "2026-11-21T00:00:00Z",
      sections: [
        { id: "brands", type: "brands", enabled: true },
        { id: "home-categories", type: "categories", enabled: false },
        { id: "articles", type: "articles", enabled: true },
      ],
    };
    const before = normalizeHomeLayoutPack(raw);
    const after = normalizeHomeLayoutPack(JSON.parse(JSON.stringify(before)));
    expect(after.sections).toEqual(before.sections);
    expect(after.sections.filter((s) => s.type === "categories")).toHaveLength(1);
    expect(after.sections[1].enabled).toBe(false);
    expect(validateHomeLayoutPack(after)).toEqual([]);
  });
});
