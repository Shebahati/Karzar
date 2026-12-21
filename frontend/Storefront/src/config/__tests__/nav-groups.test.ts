import { describe, expect, it } from "vitest";
import {
  buildNavGroups,
  categoryHref,
  filterNonEmptyTree,
  isMetrologyRoot,
  isTaxonomyRoot,
  NAV_GROUPS,
  navGroupsFromApi,
  orderedVisibleRoots,
  sortByNavOrder,
} from "@/config/nav-groups";

describe("nav-groups", () => {
  const roots = [
    { id: 56, name: "اندازه گیری دقیق", slug: "andaze-daghigh-56", product_count: 8, subcategories: [] },
    { id: 81, name: "CNC اندازه گیری", slug: "cnc-andaze-81", product_count: 1, subcategories: [] },
    { id: 87, name: "اندازه گیری آزمایشگاهی", slug: "lab-andaze-87", product_count: 1, subcategories: [] },
    { id: 3, name: "اینسرت", slug: "insert-3", product_count: 5, subcategories: [] },
    { id: 5, name: "مته", slug: "mete-5", product_count: 2, subcategories: [] },
    { id: 1, name: "ابزارگیر", slug: "abzargir-1", product_count: 3, subcategories: [] },
    { id: 9, name: "دستگاه‌های صنعتی", slug: "machines-9", product_count: 1, subcategories: [] },
    { id: 99, name: "Insert", slug: "insert-dead", product_count: 0, subcategories: [] },
  ];

  it("puts metrology first and hides empty roots", () => {
    const groups = buildNavGroups(roots);
    expect(groups[0]?.id).toBe("metrology");
    expect(groups[0]?.highlight).toBe(true);
    expect(groups[0]?.roots.map((r) => r.id)).toEqual([56, 87, 81]);
    expect(groups.some((g) => g.roots.some((r) => r.id === 99))).toBe(false);
    const cutting = groups.find((g) => g.id === "cutting");
    expect(cutting?.roots.map((r) => r.id).sort()).toEqual([3, 5]);
  });

  it("filters empty subtrees", () => {
    const tree = filterNonEmptyTree([
      {
        id: 1,
        name: "root",
        product_count: 0,
        subcategories: [
          { id: 2, name: "empty", product_count: 0, subcategories: [] },
          { id: 3, name: "full", product_count: 2, subcategories: [] },
        ],
      },
    ]);
    expect(tree).toHaveLength(1);
    expect(tree[0].subcategories?.map((c) => c.id)).toEqual([3]);
  });

  it("prefers hub href when slug present", () => {
    expect(categoryHref({ id: 56, slug: "andaze-daghigh-56" })).toBe(
      "/categories/andaze-daghigh-56",
    );
    expect(categoryHref({ id: 56 })).toBe("/catalog?category=56");
    expect(categoryHref({ id: 162, slug: "مولتی-اسپیندل-2" })).toBe("/categories/مولتی-اسپیندل");
    expect(categoryHref({ id: 162, slug: "مولتی-اسپیندل" })).toBe("/categories/مولتی-اسپیندل");
  });

  it("defines five merchandising groups", () => {
    expect(NAV_GROUPS).toHaveLength(5);
    expect(NAV_GROUPS[0].id).toBe("metrology");
  });

  it("flattens groups into ordered visible roots", () => {
    const ordered = orderedVisibleRoots(roots);
    expect(ordered.map((r) => r.id)).toEqual([56, 87, 81, 3, 5, 1, 9]);
    expect(ordered[0]?.name).toBe("اندازه گیری دقیق");
    expect(isMetrologyRoot(ordered[0]!)).toBe(true);
    expect(isMetrologyRoot(ordered[3]!)).toBe(false);
  });

  it("detects taxonomy roots via parent_id null / depth 1 (not depth 0)", () => {
    expect(isTaxonomyRoot({ parent_id: null, depth: 1 })).toBe(true);
    expect(isTaxonomyRoot({ parent_id: null, depth: 0 })).toBe(true);
    expect(isTaxonomyRoot({ parent_id: 56, depth: 2 })).toBe(false);
    expect(isTaxonomyRoot({ depth: 1 })).toBe(true);
    expect(isTaxonomyRoot({ depth: 0 })).toBe(false);
    expect(isTaxonomyRoot({ depth: 2 })).toBe(false);
  });

  it("sortByNavOrder matches orderedVisibleRoots for flat L1", () => {
    const flat = [
      { id: 5, name: "مته", product_count: 2, parent_id: null as number | null, depth: 1 },
      {
        id: 56,
        name: "اندازه گیری دقیق",
        product_count: 8,
        parent_id: null as number | null,
        depth: 1,
      },
      { id: 3, name: "اینسرت", product_count: 5, parent_id: null as number | null, depth: 1 },
    ];
    expect(sortByNavOrder(flat).map((r) => r.id)).toEqual([56, 3, 5]);
  });

  it("prefers rootCategoryIds over matchers when present", () => {
    const groups = buildNavGroups(roots, [
      {
        id: "custom",
        label: "سفارشی",
        rootCategoryIds: [5, 56],
        rootMatchers: ["اینسرت"],
      },
    ]);
    expect(groups[0]?.roots.map((r) => r.id)).toEqual([5, 56]);
  });

  it("maps API rows and hides empty when no ids match", () => {
    const defs = navGroupsFromApi([
      {
        id: 1,
        slug: "metrology",
        label: "اندازه‌گیری",
        sort_order: 0,
        highlight: true,
        root_category_ids: [56, 81, 87],
      },
    ]);
    expect(defs[0]?.rootCategoryIds).toEqual([56, 81, 87]);
    const resolved = buildNavGroups(roots, defs);
    expect(resolved[0]?.id).toBe("metrology");
    expect(resolved[0]?.roots.map((r) => r.id)).toEqual([56, 81, 87]);
  });
});
