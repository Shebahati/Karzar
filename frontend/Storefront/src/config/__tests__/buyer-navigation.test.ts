import { describe, expect, it } from "vitest";
import plan from "@/config/phase1-buyer-navigation.json";
import type { CategoryTreeNode } from "@/types/category";
import {
  buildBuyerNavigation,
  PR598_LIVE_NEW_LEAVES,
  RETAINED_LEGACY_GROUP_BY_ID,
  DIRECT_PRODUCT_PARENT_GROUP_BY_ID,
  countDistinctLinkedSubtrees,
  buyerGroupHref,
  BUYER_GROUP_ORDER,
  EXPECTED_BUYER_GROUP_LABELS,
  EXPECTED_METROLOGY_FAMILY_LABELS,
  isNavigableBuyerCategory,
} from "@/config/buyer-navigation";

describe("buyer-navigation", () => {
  const mockTree = plan.groups_and_links
    .filter((n) => n.kind === "EXISTING_CATEGORY_LINK" && n.source_category_id != null)
    .map((n) => ({
      id: n.source_category_id as number,
      name: n.display_name,
      slug: `cat-${n.source_category_id}`,
      parent_id: null as number | null,
      product_count: 10,
      subcategories: [] as never[],
    }));

  it("uses the current Admin category name rather than the frozen plan label", () => {
    const first = mockTree[0];
    const renamed = mockTree.map((node) => node.id === first.id
      ? { ...node, name: "نام جدید از پنل ادمین" }
      : node);
    const model = buildBuyerNavigation(renamed);
    const links = model.groups.flatMap((group) => group.sections.flatMap((section) => section.links));
    expect(links.find((link) => link.categoryId === first.id)?.label)
      .toBe("نام جدید از پنل ادمین");
  });

  it("honors Admin hidden flag without deleting the real category or its URL", () => {
    const first = mockTree[0];
    const hidden = mockTree.map((node) => node.id === first.id
      ? { ...node, megamenu_hidden: true }
      : node);
    const model = buildBuyerNavigation(hidden);
    const linked = model.groups.flatMap((group) => group.categoryIds);
    expect(linked).not.toContain(first.id);
    expect(hidden.find((node) => node.id === first.id)?.slug).toBe(first.slug);
  });

  it("respects an ancestor configured as megamenu_as_leaf", () => {
    const child = mockTree[0];
    const root = {
      id: 900001, name: "نمایش فقط والد", slug: "parent-only",
      parent_id: null as number | null, product_count: 15,
      megamenu_as_leaf: true,
      subcategories: [{ ...child, parent_id: 900001 }],
    };
    const tree = [root, ...mockTree.slice(1)];
    const model = buildBuyerNavigation(tree);
    expect(model.groups.flatMap((group) => group.categoryIds))
      .not.toContain(child.id);
    expect(isNavigableBuyerCategory(root.subcategories[0],
      new Map<number, typeof root | typeof child>([[root.id, root], [child.id, root.subcategories[0]]])))
      .toBe(false);
  });

  it("declares seven approved buyer groups", () => {
    expect(BUYER_GROUP_ORDER).toHaveLength(7);
    expect(Object.keys(EXPECTED_BUYER_GROUP_LABELS)).toHaveLength(7);
    expect(EXPECTED_BUYER_GROUP_LABELS["KZ.CAT.BUYER_METROLOGY"]).toBe("ابزار اندازه‌گیری");
    expect(BUYER_GROUP_ORDER).toEqual([
      "KZ.CAT.BUYER_METROLOGY",
      "KZ.CAT.BUYER_CUTTING_TOOLS",
      "KZ.CAT.BUYER_WORKHOLDING",
      "KZ.CAT.BUYER_TOOLHOLDING",
      "KZ.CAT.BUYER_THREAD_REPAIR",
      "KZ.CAT.BUYER_MACHINES",
      "KZ.CAT.BUYER_FLUIDS",
    ]);
    expect(EXPECTED_BUYER_GROUP_LABELS["KZ.CAT.BUYER_WORKHOLDING"]).toBe(
      "سه نظام گیره و فیکسچر",
    );
    expect(EXPECTED_BUYER_GROUP_LABELS["KZ.CAT.BUYER_THREAD_REPAIR"]).toBe(
      "هلی‌کویل و تعمیر رزوه",
    );
  });

  it("declares three metrology families", () => {
    expect(Object.keys(EXPECTED_METROLOGY_FAMILY_LABELS)).toHaveLength(3);
    expect(EXPECTED_METROLOGY_FAMILY_LABELS["KZ.CAT.METROLOGY_FAMILY_PRECISION"]).toBe(
      "اندازه‌گیری دقیق",
    );
  });

  it("builds buyer groups with real category hrefs (no fake ids)", () => {
    const model = buildBuyerNavigation(mockTree);
    expect(model.groups).toHaveLength(7);
    for (const group of model.groups) {
      expect(group.navigationKey.startsWith("KZ.CAT.BUYER_")).toBe(true);
      expect(group.label).toBe(EXPECTED_BUYER_GROUP_LABELS[group.navigationKey]);
      expect(group.primaryHref).toBe(buyerGroupHref(group.navigationKey));
      expect(group.primaryHref).toContain("buyer_group=");
      // A group key must never become the product API category_id.
      expect(group.primaryCategoryId == null || group.primaryHref).not.toContain(
        `category=${group.primaryCategoryId}`,
      );
      for (const section of group.sections) {
        for (const link of section.links) {
          expect(link.href).toMatch(/^\/categories\//);
          expect(link.categoryId).toBeGreaterThan(0);
        }
      }
    }
    const metrology = model.groups.find((g) => g.navigationKey === "KZ.CAT.BUYER_METROLOGY");
    expect(metrology?.sections.map((s) => s.label).sort()).toEqual(
      Object.values(EXPECTED_METROLOGY_FAMILY_LABELS).sort(),
    );
    expect(metrology?.sections.map((s) => s.label)).toEqual([
      "اندازه‌گیری دقیق",
      "تجهیزات آزمون و کنترل کیفیت",
      "اندازه‌گیری و تنظیم سی ان سی",
    ]);
    const cutting = model.groups.find(
      (g) => g.navigationKey === "KZ.CAT.BUYER_CUTTING_TOOLS",
    );
    expect(cutting?.sections.map((section) => section.label)).toEqual([
      "اینسرت و ابزارهای اینسرتی",
      "فرز انگشتی",
      "مته و سوراخ‌کاری",
      "قلاویز و حدیده",
      "هولدرهای براده‌برداری",
    ]);
    expect(cutting?.sections.reduce((count, section) => count + section.links.length, 0))
      .toBeGreaterThanOrEqual(26);
    const drillSection = cutting?.sections.find((section) =>
      section.navigationKey === "KZ.CAT.CUTTING_FAMILY_DRILLS",
    );
    expect(drillSection?.links.some((link) => link.categoryId === 47)).toBe(true);
    expect(model.groups.flatMap((group) => group.sections.map((section) => section.label)))
      .not.toContain("دسته‌های مرتبط");
  });

  it("keeps the group unfiltered until a real category link is selected", () => {
    const model = buildBuyerNavigation(mockTree);
    const group = model.groups.find((g) => g.navigationKey === "KZ.CAT.BUYER_METROLOGY");
    expect(group?.primaryHref).toBe(
      buyerGroupHref("KZ.CAT.BUYER_METROLOGY"),
    );
    const realLink = group?.sections.flatMap((section) => section.links)[0];
    expect(realLink?.href).toMatch(/^\/categories\//);
    expect(realLink?.categoryId).toBeGreaterThan(0);
  });

  it("counts each selected category subtree only once", () => {
    const makeNode = (id: number, parent_id: number | null, product_count: number) => ({
      id,
      name: `category-${id}`,
      slug: `category-${id}`,
      parent_id,
      product_count,
      subcategories: [],
    });
    // API counts already include descendants: 100 includes the child's 30
    // and the grandchild's 10. These must not be added twice.
    const nodes = [
      makeNode(10, null, 100),
      makeNode(11, 10, 30),
      makeNode(12, 11, 10),
      makeNode(20, null, 4),
    ];
    const byId = new Map(nodes.map((node) => [node.id, node] as const));
    expect(countDistinctLinkedSubtrees([10, 11, 12, 20], byId)).toBe(104);
    expect(countDistinctLinkedSubtrees([11, 12, 20], byId)).toBe(34);
    expect(countDistinctLinkedSubtrees([12, 20], byId)).toBe(14);
  });

  it("renders all 108 planned real categories, including nested category descendants", () => {
    const model = buildBuyerNavigation(mockTree);
    const byKey = new Map(plan.groups_and_links.map((node) => [node.navigation_key, node]));
    const plannedLinks = plan.groups_and_links.filter(
      (node) => node.kind === "EXISTING_CATEGORY_LINK",
    );
    expect(plannedLinks).toHaveLength(108);

    for (const node of plannedLinks) {
      let parentKey = node.parent_navigation_key;
      while (parentKey && !BUYER_GROUP_ORDER.includes(parentKey)) {
        parentKey = byKey.get(parentKey)?.parent_navigation_key ?? "";
      }
      expect(parentKey).not.toBe("");
      const group = model.groups.find((entry) => entry.navigationKey === parentKey);
      const renderedIds =
        group?.sections.flatMap((section) => section.links.map((link) => link.categoryId)) ?? [];
      expect(renderedIds).toContain(node.source_category_id);
    }
  });

  it.each([false, true])("renders exactly one canonical multi-spindle link (consolidated=%s)", (consolidated) => {
    const leaf: CategoryTreeNode = {
      id: 162,
      name: "مولتی اسپیندل",
      slug: consolidated ? "مولتی-اسپیندل" : "مولتی-اسپیندل-2",
      parent_id: consolidated ? 9 : 161,
      product_count: 57,
      subcategories: [],
    };
    const children: CategoryTreeNode[] = consolidated ? [leaf] : [{
      id: 161, name: "مولتی اسپیندل", slug: "مولتی-اسپیندل",
      parent_id: 9, product_count: 57, subcategories: [leaf],
    }];
    const root: CategoryTreeNode = {
      id: 9, name: "دستگاه‌های صنعتی", slug: "machines", parent_id: null,
      product_count: 57, subcategories: children,
    };
    const navigation = buildBuyerNavigation([root]);
    const links = navigation.groups.flatMap((group) => group.sections.flatMap((section) => section.links))
      .filter((link) => link.categoryId === 161 || link.categoryId === 162);
    expect(links).toHaveLength(1);
    expect(links[0]).toMatchObject({
      categoryId: 162,
      href: "/categories/مولتی-اسپیندل",
      productCount: 57,
    });
  });

  it("does not invent links when live categories have no active products", () => {
    // Provide every planned + legacy ID with an explicit zero API subtree count:
    // mock-only plan augmentation must not create artificial positive links.
    const emptyTree = [
      ...mockTree.map((node) => ({ ...node, product_count: 0 })),
      ...plan.legacy_access.map((row) => ({
        id: row.category_id,
        name: row.name,
        slug: row.slug,
        parent_id: row.parent_id,
        product_count: 0,
        subcategories: [] as never[],
      })),
    ];
    const model = buildBuyerNavigation(emptyTree);
    expect(model.groups).toHaveLength(7);
    expect(model.groups.every((group) =>
      group.sections.length === 0 && group.productCount === 0 && group.categoryIds.length === 0,
    )).toBe(true);
    expect(model.legacyAccess).toHaveLength(0);
  });

  it("keeps the legacy Helicoil category in the thread-repair chooser", () => {
    const zeroPlanned = mockTree.map((node) => ({ ...node, product_count: 0 }));
    const legacyTree = plan.legacy_access.map((row) => ({
      id: row.category_id,
      name: row.name,
      slug: row.slug,
      parent_id: row.parent_id,
      product_count: row.category_id === 55 ? 29 : 0,
      subcategories: [] as never[],
    }));
    const model = buildBuyerNavigation([...zeroPlanned, ...legacyTree]);
    const thread = model.groups.find(
      (group) => group.navigationKey === "KZ.CAT.BUYER_THREAD_REPAIR",
    );
    const fluids = model.groups.find((group) => group.navigationKey === "KZ.CAT.BUYER_FLUIDS");
    expect(thread?.categoryIds).toEqual([55]);
    expect(thread?.sections.flatMap((section) => section.links).map((link) => link.categoryId))
      .toEqual([55]);
    expect(fluids?.categoryIds).toEqual([]);
  });

  it("preserves legacy deferred category links", () => {
    const legacyIds = plan.legacy_access.map((r) => r.category_id);
    const legacyTree = legacyIds.map((id) => ({
      id,
      name: `legacy-${id}`,
      slug: `legacy-${id}`,
      parent_id: null as number | null,
      product_count: 5,
      subcategories: [] as never[],
    }));
    const model = buildBuyerNavigation([...mockTree, ...legacyTree]);
    expect(model.legacyAccess.length).toBe(legacyIds.length);
    for (const link of model.legacyAccess) {
      expect(legacyIds).toContain(link.categoryId);
      expect(link.href).toMatch(/^\/categories\//);
    }
  });

  it("places seven populated former legacy categories inside their approved buyer groups", () => {
    const expected = new Map<number, string>([
      [47, "KZ.CAT.BUYER_CUTTING_TOOLS"],
      [55, "KZ.CAT.BUYER_THREAD_REPAIR"],
      [116, "KZ.CAT.BUYER_WORKHOLDING"],
      [117, "KZ.CAT.BUYER_WORKHOLDING"],
      [125, "KZ.CAT.BUYER_MACHINES"],
      [156, "KZ.CAT.BUYER_FLUIDS"],
      [164, "KZ.CAT.BUYER_MACHINES"],
    ]);
    expect(Object.entries(RETAINED_LEGACY_GROUP_BY_ID)
      .map(([id, group]) => [Number(id), group]))
      .toEqual([...expected.entries()].map(([id, group]) => [id, group]));
    const legacyTree = plan.legacy_access.map((row) => ({
      id: row.category_id,
      name: row.name,
      slug: row.slug,
      parent_id: row.parent_id,
      product_count: 5,
      subcategories: [] as never[],
    }));
    const navigation = buildBuyerNavigation([...mockTree, ...legacyTree]);
    for (const row of plan.legacy_access) {
      const owning = navigation.groups.filter((g) => g.categoryIds.includes(row.category_id));
      const target = expected.get(row.category_id);
      if (!target) {
        expect([158, 160]).toContain(row.category_id);
        expect(owning).toHaveLength(0);
        continue;
      }
      expect(owning.map((g) => g.navigationKey)).toEqual([target]);
      const links = owning[0].sections.flatMap((section) => section.links)
        .filter((link) => link.categoryId === row.category_id);
      expect(links).toHaveLength(1);
      expect(links[0].href).toBe(`/categories/${row.slug}`);
    }
  });
  it("links populated structural parent hubs to their single correct buyer group", () => {
    const expected = new Map<number, string>([
      [4, "KZ.CAT.BUYER_CUTTING_TOOLS"],
      [1, "KZ.CAT.BUYER_TOOLHOLDING"],
      [154, "KZ.CAT.BUYER_FLUIDS"],
      [5, "KZ.CAT.BUYER_CUTTING_TOOLS"],
    ]);
    expect(DIRECT_PRODUCT_PARENT_GROUP_BY_ID).toEqual(Object.fromEntries(expected));
    const parents = [...expected.keys()].map((id) => ({
      id, name: `structural-parent-${id}`, slug: `structural-parent-${id}`,
      parent_id: null as number | null, product_count: 8,
      subcategories: [{ id: 90000 + id, name: `child-${id}`, slug: `child-${id}`,
        parent_id: id, product_count: 5, subcategories: [] as never[] }],
    }));
    const model = buildBuyerNavigation([...mockTree, ...parents]);
    expect(model.groups.flatMap((group) => group.sections.map((section) => section.label)))
      .not.toContain("دسته‌های اصلی");
    for (const [id, target] of expected) {
      const owners = model.groups.filter((g) => g.categoryIds.includes(id));
      expect(owners.map((g) => g.navigationKey)).toEqual([target]);
      const links = owners[0].sections.flatMap((section) => section.links)
        .filter((link) => link.categoryId === id);
      expect(links).toHaveLength(1);
      expect(links[0].href).toBe(`/categories/structural-parent-${id}`);
      expect(links[0].productCount).toBe(8);
      if (id === 4 || id === 5) {
        const expectedSection = id === 4
          ? "KZ.CAT.CUTTING_FAMILY_ENDMILLS"
          : "KZ.CAT.CUTTING_FAMILY_DRILLS";
        expect(owners[0].sections.find((section) => section.navigationKey === expectedSection)
          ?.links.some((link) => link.categoryId === id)).toBe(true);
      }
    }
  });

  it("omits structural parents without directly assigned active products", () => {
    const parents = [
      { id: 4, name: "ابزار انگشتی", slug: "parent-four", parent_id: null,
        product_count: 5, subcategories: [{ id: 90004, name: "child", slug: "child",
          parent_id: 4, product_count: 5, subcategories: [] as never[] }] },
      { id: 1, name: "ابزارگیر", slug: "parent-one", parent_id: null,
        product_count: 4, subcategories: [{ id: 90001, name: "child", slug: "child",
          parent_id: 1, product_count: 5, subcategories: [] as never[] }] },
      { id: 154, name: "لوازم جانبی صنعتی", slug: "parent-154", parent_id: null,
        product_count: 0, subcategories: [] as never[] },
    ];
    const model = buildBuyerNavigation([...mockTree, ...parents]);
    const ids = model.groups.flatMap((group) => group.categoryIds);
    expect(ids).not.toContain(4);
    expect(ids).not.toContain(1);
    expect(ids).not.toContain(154);
    expect(ids).not.toContain(5); // missing live parent must not be fabricated
  });
  it("only exposes PR598 new categories when the live tree contains a real, nonempty matching leaf", () => {
    const annular = {
      id: 991234, name: "گردبر مگنت (Annular Cutter)", slug: "annular-cutters",
      parent_id: 5, product_count: 187, subcategories: [] as never[],
    };
    const before = buildBuyerNavigation(mockTree);
    const beforeCutting = before.groups.find((g) => g.navigationKey === "KZ.CAT.BUYER_CUTTING_TOOLS");
    expect(beforeCutting?.categoryIds).not.toContain(annular.id);

    const after = buildBuyerNavigation([...mockTree, annular]);
    const cutting = after.groups.find((g) => g.navigationKey === "KZ.CAT.BUYER_CUTTING_TOOLS");
    const hits = cutting?.sections.flatMap((section) => section.links)
      .filter((link) => link.categoryId === annular.id) ?? [];
    expect(hits).toHaveLength(1);
    expect(hits[0].href).toBe("/categories/annular-cutters");
    expect(hits[0].productCount).toBe(187);
    expect(cutting?.categoryIds).toContain(annular.id);
  });

  it("refuses empty, fake-parent or wrong-name PR598 categories", () => {
    const invalid = [
      { id: 991235, name: "گردبر مگنت (Annular Cutter)", slug: "empty-annular",
        parent_id: 5, product_count: 0, subcategories: [] as never[] },
      { id: 991236, name: "گردبر مگنت (Annular Cutter)", slug: "wrong-parent",
        parent_id: 9, product_count: 50, subcategories: [] as never[] },
      { id: 991237, name: "سه‌نظام عمومی", slug: "fake-drill-chuck",
        parent_id: 1, product_count: 50, subcategories: [] as never[] },
    ];
    const m = buildBuyerNavigation([...mockTree, ...invalid]);
    const allIds = m.groups.flatMap((g) => g.categoryIds);
    for (const category of invalid) expect(allIds).not.toContain(category.id);
  });

  it("maps all 19 created PR598 categories to live-only category links without duplicates", () => {
    expect(PR598_LIVE_NEW_LEAVES).toHaveLength(19);
    expect(new Set(PR598_LIVE_NEW_LEAVES.map((s) => s.code)).size).toBe(19);
    expect(new Set(PR598_LIVE_NEW_LEAVES.map((s) => s.canonicalSlug)).size).toBe(19);
    const live = PR598_LIVE_NEW_LEAVES.map((s, i) => ({
      id: 990000 + i, name: s.categoryName, slug: s.canonicalSlug,
      parent_id: s.parentCategoryId, product_count: 3,
      subcategories: [] as never[],
    }));
    const model = buildBuyerNavigation([...mockTree, ...live]);
    for (let i = 0; i < live.length; i++) {
      const node = live[i];
      const group = model.groups.find((g) => g.navigationKey === PR598_LIVE_NEW_LEAVES[i].buyerGroupKey);
      const links = group?.sections.flatMap((s) => s.links).filter((l) => l.categoryId === node.id) ?? [];
      expect(links).toHaveLength(1);
      expect(links[0].href).toBe(`/categories/${node.slug}`);
    }
  });

  it("rejects a category that impersonates an approved leaf with an unapproved slug", () => {
    const spec = PR598_LIVE_NEW_LEAVES.find((s) => s.code === "TOOL_CNC_DRILL_CHUCK")!;
    const fake = {
      id: 998888, name: spec.categoryName, parent_id: spec.parentCategoryId,
      slug: "unapproved-cnc-drill-chucks", product_count: 40,
      subcategories: [] as never[],
    };
    const model = buildBuyerNavigation([...mockTree, fake]);
    expect(model.groups.flatMap((g) => g.categoryIds)).not.toContain(fake.id);
  });

  it("refuses ambiguous duplicate exact-name/parent/slug new categories", () => {
    const spec = PR598_LIVE_NEW_LEAVES.find((s) => s.code === "IND_CLEANER")!;
    const dupes = [991111, 991112].map((id) => ({
      id, name: spec.categoryName, parent_id: spec.parentCategoryId,
      slug: spec.canonicalSlug, product_count: 5, subcategories: [] as never[],
    }));
    const model = buildBuyerNavigation([...mockTree, ...dupes]);
    for (const node of dupes) expect(model.groups.flatMap((g) => g.categoryIds)).not.toContain(node.id);
  });

});
