import { describe, expect, it } from "vitest";
import { defaultHomeLayoutPack, normalizeHomeLayoutPack } from "./home-layout";

describe("home category grid layout contract", () => {
  it("exposes categories as a first-class disabled default after PR614", () => {
    const pack = defaultHomeLayoutPack();
    expect(pack.sections[0]).toEqual({
      id: "home-categories",
      type: "categories",
      enabled: false,
    });
  });

  it("preserves legacy v1 layouts without resurrecting the removed grid", () => {
    const pack = normalizeHomeLayoutPack({
      version: 1,
      publishedAt: "2026-11-20T14:00:00Z",
      sections: [
        { id: "discounts", type: "discounts", enabled: true },
        { id: "carousel-industrial", type: "category_carousel", enabled: false,
          categoryId: 121, title: "دستگاه‌های صنعتی" },
      ],
    });
    expect(pack.publishedAt).toBe("2026-11-20T14:00:00Z");
    expect(pack.sections.map((s) => s.id)).toEqual([
      "home-categories",
      "discounts",
      "carousel-industrial",
    ]);
    expect(pack.sections[0].enabled).toBe(false);
    expect(pack.sections[2].enabled).toBe(false);
  });

  it("allows explicit admin opt-in without duplicating the section", () => {
    const pack = normalizeHomeLayoutPack({
      version: 1,
      publishedAt: "2026-11-22T00:00:00Z",
      sections: [
        { id: "brands", type: "brands", enabled: true },
        { id: "home-categories", type: "categories", enabled: true },
        { id: "contact", type: "contact", enabled: true },
      ],
    });
    expect(pack.sections.filter((s) => s.type === "categories")).toEqual([
      { id: "home-categories", type: "categories", enabled: true },
    ]);
    expect(pack.sections[1].type).toBe("categories");
  });

  it("honors explicit disable and configured position, without adding another grid", () => {
    const pack = normalizeHomeLayoutPack({
      version: 1,
      publishedAt: "2026-11-21T00:00:00Z",
      sections: [
        { id: "brands", type: "brands", enabled: true },
        { id: "home-categories", type: "categories", enabled: false },
        { id: "contact", type: "contact", enabled: true },
      ],
    });
    expect(pack.sections.map((s) => s.type)).toEqual([
      "brands",
      "categories",
      "contact",
    ]);
    expect(pack.sections.filter((s) => s.type === "categories")).toHaveLength(1);
    expect(pack.sections[1].enabled).toBe(false);
  });
});
