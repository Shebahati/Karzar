import { describe, expect, it } from "vitest";
import plan from "@/config/phase1-buyer-navigation.json";
import {
  buildBuyerNavigation,
  BUYER_GROUP_ORDER,
  EXPECTED_BUYER_GROUP_LABELS,
  EXPECTED_METROLOGY_FAMILY_LABELS,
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

  it("declares seven approved buyer groups", () => {
    expect(BUYER_GROUP_ORDER).toHaveLength(7);
    expect(Object.keys(EXPECTED_BUYER_GROUP_LABELS)).toHaveLength(7);
    expect(EXPECTED_BUYER_GROUP_LABELS["KZ.CAT.BUYER_METROLOGY"]).toBe("ابزار اندازه‌گیری");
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
      if (group.productCount > 0) {
        expect(group.primaryHref.startsWith("/categories/")).toBe(true);
      } else {
        expect(group.primaryHref).toBe("/catalog");
      }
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
});
