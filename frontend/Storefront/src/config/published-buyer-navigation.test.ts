import { describe, expect, it } from "vitest";
import { buildPublishedBuyerNavigation, resolveLegacyBuyerGroupKey, validatePublishedL1Groups } from "./published-buyer-navigation";
import type { CategoryTreeNode } from "@/types/category";
import type { NavGroupApiRow } from "@/config/nav-groups";
import type { BuyerNavigationModel } from "@/config/buyer-navigation";

const tree: CategoryTreeNode[] = [
  {
    id: 9, name: "دستگاه‌های صنعتی", slug: "industrial-machines", parent_id: null,
    product_count: 120, subcategories: [
      {
        id: 121, name: "ابزار تیزکن", slug: "tool-sharpener", parent_id: 9,
        product_count: 99, subcategories: [
          { id: 212, name: "ابزار تیزکن فرعی", slug: "sharpener-child", parent_id: 121,
            product_count: 11, subcategories: [] },
        ],
      },
    ],
  },
  {
    id: 56, name: "اندازه‌گیری", slug: "metrology", parent_id: null,
    product_count: 40, subcategories: [],
  },
];

const groups: NavGroupApiRow[] = [{
  id: 1, slug: "machines", label: "ماشین‌آلات", sort_order: 2,
  highlight: true, root_category_ids: [9],
}];

describe("Canon D1 published buyer navigation", () => {
  it("uses only accepted L1 membership and real descendant IDs/names/URLs", () => {
    const result = buildPublishedBuyerNavigation(tree, groups);
    const machines = result.groups[0];
    expect(machines.navigationKey).toBe("machines");
    expect(machines.label).toBe("ماشین‌آلات");
    expect(machines.primaryHref).toBe("/catalog?buyer_group=machines");
    expect(machines.sections.map((section) => section.label)).toEqual(["دستگاه‌های صنعتی"]);
    expect(machines.categoryIds).toEqual([9, 121, 212]);
    expect(machines.productCount).toBe(120); // subtree counts, not 120+99+11
    expect(machines.sections[0].links.map((link) => link.href)).toEqual([
      "/categories/industrial-machines",
      "/categories/tool-sharpener",
      "/categories/sharpener-child",
    ]);
    expect(result.groups[1].navigationKey).toBe("root-56"); // unassigned L1 still reachable
  });

  it("honors hidden and as-leaf flags without mutating the commerce tree", () => {
    const local = tree.map((root) =>
      root.id !== 9 ? root : {
        ...root,
        megamenu_as_leaf: false,
        subcategories: root.subcategories.map((child) => ({ ...child, megamenu_as_leaf: true })),
      });
    const result = buildPublishedBuyerNavigation(local, groups);
    expect(result.groups[0].categoryIds).toEqual([9, 121]);
    const hidden = local.map((root) =>
      root.id === 9 ? { ...root, subcategories: root.subcategories.map(
        (child) => ({ ...child, megamenu_hidden: true }),
      ) } : root);
    expect(buildPublishedBuyerNavigation(hidden, groups).groups[0].categoryIds).toEqual([9]);
  });

  it("never maps a child-only ID as a group root", () => {
    const invalid = [{ ...groups[0], root_category_ids: [121] }];
    const result = buildPublishedBuyerNavigation(tree, invalid);
    expect(result.groups.some((group) => group.navigationKey === "machines")).toBe(false);
    expect(result.groups.map((group) => group.navigationKey).sort())
      .toEqual(["root-56", "root-9"]);
  });

  it("surfaces stale, child-only and repeated published IDs before cutover", () => {
    const invalid: NavGroupApiRow[] = [
      { ...groups[0], root_category_ids: [121, 999] },
      { ...groups[0], id: 2, slug: "other", root_category_ids: [121] },
    ];
    const issues = validatePublishedL1Groups(tree, invalid);
    expect(issues.some((issue) => issue.includes("L1"))).toBe(true);
    expect(issues.some((issue) => issue.includes("999"))).toBe(true);
    expect(issues.some((issue) => issue.includes("هم در"))).toBe(true);
    expect(validatePublishedL1Groups(tree, groups)).toEqual([]);
    expect(validatePublishedL1Groups(tree, groups, [121]).some(
      (issue) => issue.includes("L1"),
    )).toBe(true);
    expect(validatePublishedL1Groups(tree, groups, [9]).some(
      (issue) => issue.includes("هم در گروه فعال"),
    )).toBe(true);
    expect(validatePublishedL1Groups(tree, groups, [999]).some(
      (issue) => issue.includes("وجود ندارد"),
    )).toBe(true);
  });

  it("does not accidentally show roots of disabled Admin groups as singleton tiles", () => {
    const result = buildPublishedBuyerNavigation(tree, groups, [56]);
    expect(result.groups.map((group) => group.navigationKey)).toEqual(["machines"]);
    expect(result.groups[0].categoryIds).toContain(121);
  });

  it("treats an intentionally empty public publication as no navigation", () => {
    expect(buildPublishedBuyerNavigation(tree, []).groups).toEqual([]);
  });

  it("does not duplicate links when groups repeat the same L1 ID", () => {
    const result = buildPublishedBuyerNavigation(tree, [
      groups[0],
      { id: 2, slug: "second", label: "Second", sort_order: 3,
        root_category_ids: [9, 56] },
    ]);
    expect(result.groups[0].categoryIds).toContain(9);
    expect(result.groups[1].categoryIds).toEqual([56]);
  });

  it("only translates legacy group bookmarks when destination is unambiguous", () => {
    const old: BuyerNavigationModel = { legacyAccess: [], groups: [{
      navigationKey: "KZ.CAT.BUYER_MACHINES", label: "Old",
      highlight: false, sections: [], categoryIds: [121],
      productCount: 99, primaryHref: "", primaryCategoryId: 121, iconCategoryId: 121,
    }] };
    const now = buildPublishedBuyerNavigation(tree, groups);
    expect(resolveLegacyBuyerGroupKey("KZ.CAT.BUYER_MACHINES", old, now)).toBe("machines");
    expect(resolveLegacyBuyerGroupKey("machines", old, now)).toBe("machines");
    expect(resolveLegacyBuyerGroupKey("KZ.CAT.BUYER_UNKNOWN", old, now)).toBeNull();
    const ambiguous: BuyerNavigationModel = {
      ...now,
      groups: [...now.groups, { ...now.groups[0], navigationKey: "other" }],
    };
    expect(resolveLegacyBuyerGroupKey("KZ.CAT.BUYER_MACHINES", old, ambiguous)).toBeNull();
  });
});
