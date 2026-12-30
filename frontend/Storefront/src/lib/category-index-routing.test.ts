import { describe, expect, it } from "vitest";
import { FINAL_L1_CATEGORIES, FINAL_L1_MOCK_IDS } from "@/config/l1-categories";
import { categoryIndexCardCapacity, resolveCategoryIndexEntries } from "@/lib/category-index-routing";
import type { CategoryTreeNode } from "@/types/category";

function node(
  id: number, name: string, slug: string, product_count: number,
  subcategories: CategoryTreeNode[] = [],
): CategoryTreeNode {
  return { id, name, slug, product_count, parent_id: null, subcategories };
}

// Deliberately put the previously mis-selected roots before the correct ones.
function productionTree(): CategoryTreeNode[] {
  return [
    node(87, "اندازه گیری آزمایشگاهی", "اندازه-گیری-آزمایشگاهی", 92),
    node(2, "ابزار اینسرتی", "ابزار-اینسرتی", 205),
    node(8, "ابزار گیرشی", "ابزار-گیرشی", 367),
    node(154, "لوازم جانبی صنعتی", "لوازم-جانبی-صنعتی", 28, [
      { ...node(155, "روغن و روانکار", "روغن-و-روانکار", 25), parent_id: 154 },
    ]),
    node(56, "اندازه گیری دقیق", "اندازه-گیری-دقیق", 2404),
    node(81, "اندازه گیری فرز CNC", "cnc-اندازه-گیری", 12),
    node(165, "اینسرت", "اینسرت", 788),
    node(4, "ابزار انگشتی", "ابزار-انگشتی", 504),
    node(6, "قلاویز", "قلاویز", 466, [
      { ...node(55, "هلی‌کویل", "هلی‌کویل-(helicoil)", 165), parent_id: 6 },
    ]),
    node(5, "مته", "مته", 554),
    node(1, "ابزارگیر", "ابزارگیر", 561),
    node(9, "دستگاه‌های صنعتی", "دستگاه‌های-صنعتی", 401),
  ];
}

describe("category index exact routing", () => {
  it("renders all 13 verified production targets exactly and in merchandising order", () => {
    const cards = resolveCategoryIndexEntries(productionTree(), false);
    expect(cards.map(({ key, live }) => [key, live.id, live.slug])).toEqual([
      ["metrology-precision", 56, "اندازه-گیری-دقیق"],
      ["metrology-cnc", 81, "cnc-اندازه-گیری"],
      ["metrology-laboratory", 87, "اندازه-گیری-آزمایشگاهی"],
      ["insert-tools", 2, "ابزار-اینسرتی"],
      ["inserts", 165, "اینسرت"],
      ["endmills", 4, "ابزار-انگشتی"],
      ["taps", 6, "قلاویز"],
      ["drills", 5, "مته"],
      ["toolholders", 1, "ابزارگیر"],
      ["workholding", 8, "ابزار-گیرشی"],
      ["industrial-machines", 9, "دستگاه‌های-صنعتی"],
      ["heli-coil", 55, "هلی‌کویل-(helicoil)"],
      ["lubricants", 155, "روغن-و-روانکار"],
    ]);
    expect(cards.slice(0, 3).map((c) => c.name)).toEqual([
      "اندازه‌گیری دقیق", "اندازه‌گیری فرز CNC", "اندازه‌گیری آزمایشگاهی",
    ]);
    expect(new Set(cards.map((c) => c.live.slug)).size).toBe(13);
    expect(new Set(cards.map((c) => c.key)).size).toBe(13);
    expect(categoryIndexCardCapacity(false)).toBe(13);
  });

  it("is independent of API tree order", () => {
    const a = resolveCategoryIndexEntries(productionTree(), false);
    const b = resolveCategoryIndexEntries(productionTree().reverse(), false);
    expect(b).toEqual(a);
  });

  it("keeps nested Heli-coil and actual lubricant routes, not their parent aliases", () => {
    const cards = resolveCategoryIndexEntries(productionTree(), false);
    expect(cards.find((c) => c.key === "heli-coil")?.live.id).toBe(55);
    expect(cards.find((c) => c.key === "lubricants")?.live.id).toBe(155);
  });

  it("fails closed for missing, empty, incorrect, or unapproved destinations", () => {
    const bad = [
      node(1, "ابزارگیر", "abzargir", 50), // correct ID, wrong slug
      node(999, "اینسرت", "اینسرت", 80), // correct slug, wrong ID
      node(2, "ابزار اینسرتی", "ابزار-اینسرتی", 0), // empty
      node(11, "ابزار کارگاهی", "abzar-kargahi", 10), // unapproved production
      node(56, "اندازه گیری دقیق", "اندازه-گیری-دقیق", NaN),
      node(81, "اندازه گیری فرز CNC", "cnc-اندازه-گیری", -1),
    ];
    expect(resolveCategoryIndexEntries([], false)).toEqual([]);
    expect(resolveCategoryIndexEntries(bad, false)).toEqual([]);
  });

  it("does not confuse similar roots when only one actually exists", () => {
    const cards = resolveCategoryIndexEntries([
      node(2, "ابزار اینسرتی", "ابزار-اینسرتی", 205),
      node(8, "ابزار گیرشی", "ابزار-گیرشی", 367),
      node(87, "اندازه گیری آزمایشگاهی", "اندازه-گیری-آزمایشگاهی", 92),
    ], false);
    expect(cards.map((c) => c.key)).toEqual([
      "metrology-laboratory", "insert-tools", "workholding",
    ]);
  });

  it("rejects duplicated IDs and duplicated slugs regardless of tree order", () => {
    const tree = [
      node(1, "ابزارگیر", "ابزارگیر", 561),
      node(1, "duplicate", "other", 1),
      node(2, "ابزار اینسرتی", "ابزار-اینسرتی", 205),
      node(999, "duplicate", "ابزار-اینسرتی", 10),
    ];
    expect(resolveCategoryIndexEntries(tree, false)).toEqual([]);
    expect(resolveCategoryIndexEntries(tree.reverse(), false)).toEqual([]);
  });

  it("preserves all 12 valid mock categories in their existing order", () => {
    const tree = FINAL_L1_CATEGORIES.map((c) =>
      node(FINAL_L1_MOCK_IDS[c.key], c.name, c.slug, 3),
    );
    const cards = resolveCategoryIndexEntries(tree.reverse(), true);
    expect(cards.map(({ key, name, live }) => [key, name, live.slug])).toEqual(
      FINAL_L1_CATEGORIES.map((c) => [c.key, c.name, c.slug]),
    );
    expect(categoryIndexCardCapacity(true)).toBe(12);
    expect(resolveCategoryIndexEntries(tree, false)).toEqual([]);
    expect(resolveCategoryIndexEntries(productionTree(), true)).toEqual([]);
  });

  it("keeps real mock fixtures reachable, but not a missing or empty mock workshop card", () => {
    const heli = node(9, "هلی کویل", "heli-coil", 10);
    const workshop = node(11, "ابزار کارگاهی", "abzar-kargahi", 3);
    const cards = resolveCategoryIndexEntries([heli, workshop], true);
    expect(cards.map((c) => c.live.slug)).toEqual(["heli-coil", "abzar-kargahi"]);
    expect(resolveCategoryIndexEntries([heli, { ...workshop, product_count: 0 }], true).map((c) => c.key)).toEqual(["heli-coil"]);
    expect(resolveCategoryIndexEntries([node(999, "هلی کویل", "heli-coil", 10)], true)).toEqual([]);
  });
});
