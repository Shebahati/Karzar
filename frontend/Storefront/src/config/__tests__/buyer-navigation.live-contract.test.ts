// @vitest-environment node
// This opt-in integration test uses native Node fetch (no happy-dom browser CORS preflight).
import { describe, expect, it } from "vitest";
import plan from "@/config/phase1-buyer-navigation.json";
import {
  buildBuyerNavigation,
  flattenCategoryTree,
  BUYER_GROUP_ORDER,
  RETAINED_LEGACY_GROUP_BY_ID,
  DIRECT_PRODUCT_PARENT_GROUP_BY_ID,
  PR598_LIVE_NEW_LEAVES,
  isNavigableBuyerCategory,
} from "@/config/buyer-navigation";
import type { CategoryTreeNode } from "@/types/category";

/**
 * Opt-in READ-ONLY contract against the public category tree.
 * Do NOT run as a default CI/unit test: the upstream can be unavailable.
 * Run: RUN_READONLY_LIVE_CONTRACT=1 NEXT_PUBLIC_USE_MOCK=false \\
 *      npm test -- src/config/__tests__/buyer-navigation.live-contract.test.ts
 */
describe.skipIf(process.env.RUN_READONLY_LIVE_CONTRACT !== "1")(
  "buyer-navigation live category-tree contract (READ ONLY)",
  () => {
    it("maps all planned real categories to the right group without exposing zero-count links", async () => {
      // This opt-in test sets USE_MOCK=false; an unavailable API tree must not
      // show planned categories as if their live links were available.
      expect(buildBuyerNavigation([])).toEqual({ groups: [], legacyAccess: [] });
      const response = await fetch(
        "https://api.karzartools.com/api/v1/categories/tree",
        { method: "GET", signal: AbortSignal.timeout(20_000), headers: { Accept: "application/json" } },
      );
      expect(response.ok, `GET categories/tree: HTTP ${response.status}`).toBe(true);
      const tree = (await response.json()) as CategoryTreeNode[];
      expect(Array.isArray(tree)).toBe(true);
      const byId = flattenCategoryTree(tree);
      expect(byId.size).toBeGreaterThan(0);

      const planned = plan.groups_and_links.filter(
        (node) => node.kind === "EXISTING_CATEGORY_LINK" && node.source_category_id != null,
      );
      expect(planned).toHaveLength(108);
      const missing = planned
        .map((node) => node.source_category_id)
        .filter((id) => !byId.has(id as number));
      expect(missing, "Planned category IDs missing from the live API").toEqual([]);

      const navigation = buildBuyerNavigation(tree);
      expect(navigation.groups.map((group) => group.navigationKey)).toEqual(BUYER_GROUP_ORDER);

      const byKey = new Map(plan.groups_and_links.map((node) => [node.navigation_key, node]));
      for (const node of planned) {
        const categoryId = node.source_category_id as number;
        let parentKey = node.parent_navigation_key;
        const seen = new Set<string>();
        while (parentKey && !BUYER_GROUP_ORDER.includes(parentKey)) {
          expect(seen.has(parentKey), `Cycle in navigation ancestors: ${parentKey}`).toBe(false);
          seen.add(parentKey);
          parentKey = byKey.get(parentKey)?.parent_navigation_key ?? "";
        }
        expect(parentKey, `Missing top buyer group for category ${categoryId}`).not.toBe("");
        const group = navigation.groups.find((entry) => entry.navigationKey === parentKey);
        const isVisible = group?.categoryIds.includes(categoryId) ?? false;
        const isNavigable = isNavigableBuyerCategory(byId.get(categoryId), byId);
        expect(isVisible, `Category ${categoryId} visibility mismatch`).toBe(isNavigable);
      }

      for (const row of plan.legacy_access) {
        const linked = navigation.legacyAccess.some((entry) => entry.categoryId === row.category_id);
        expect(linked).toBe(isNavigableBuyerCategory(byId.get(row.category_id), byId));
      }

      // Retained category hubs must be reachable within their new buyer groups.
      for (const row of plan.legacy_access) {
        const groupKey = RETAINED_LEGACY_GROUP_BY_ID[row.category_id];
        const groups = navigation.groups.filter((g) => g.categoryIds.includes(row.category_id));
        expect(groups.map((g) => g.navigationKey), `Legacy ${row.category_id} group`)
          .toEqual(groupKey && isNavigableBuyerCategory(byId.get(row.category_id), byId) ? [groupKey] : []);
      }

      // Cover all P1/P3/P5 new categories without guessing their DB IDs.
      expect(PR598_LIVE_NEW_LEAVES).toHaveLength(19);
      for (const spec of PR598_LIVE_NEW_LEAVES) {
        const matches = [...byId.values()].filter((cat) =>
          cat.name === spec.categoryName &&
          cat.slug === spec.canonicalSlug &&
          cat.parent_id === spec.parentCategoryId &&
          (cat.product_count ?? 0) > 0,
        );
        expect(matches, `PR598 category ${spec.canonicalSlug}`).toHaveLength(1);
        const groups = navigation.groups.filter((g) => g.categoryIds.includes(matches[0].id));
        expect(groups.map((g) => g.navigationKey)).toEqual(
          isNavigableBuyerCategory(matches[0], byId) ? [spec.buyerGroupKey] : [],
        );
      }
      // Structural parent hubs must expose directly assigned products, not only descendants.
      // They are missing from the buyer category-link plan by design.
      for (const [rawId, groupKey] of Object.entries(DIRECT_PRODUCT_PARENT_GROUP_BY_ID)) {
        const id = Number(rawId);
        const node = byId.get(id);
        expect(node, `Structural parent ${id} is missing from live tree`).toBeDefined();
        const childCount = (node?.subcategories ?? []).reduce(
          (total, child) => total + (child.product_count ?? 0), 0,
        );
        const directlyAssigned = (node?.product_count ?? 0) - childCount;
        const linkedGroups = navigation.groups.filter((group) => group.categoryIds.includes(id));
        expect(linkedGroups.map((group) => group.navigationKey), `Parent ${id}: direct=${directlyAssigned}`)
          .toEqual(directlyAssigned > 0 && isNavigableBuyerCategory(node, byId) ? [groupKey] : []);
      }
      // A live category can be an unlisted structural parent. That is safe
      // only if every ACTIVE directly assigned product is still reachable from
      // a linked ancestor or the category's own hub. Subtree totals are
      // additive because products have one primary category_id.
      const reachableCategoryIds = new Set<number>(
        navigation.groups.flatMap((group) => group.categoryIds),
      );
      const unlinkedWithActiveDirectProducts: Array<{
        id: number;
        name: string;
        directActiveCount: number;
      }> = [];
      const inspect = (node: CategoryTreeNode, linkedAncestor: boolean): void => {
        const children = node.subcategories ?? [];
        const subtree = node.product_count ?? 0;
        const childTotals = children.reduce(
          (sum, child) => sum + (child.product_count ?? 0), 0,
        );
        const directlyAssigned = subtree - childTotals;
        const reachable = linkedAncestor || reachableCategoryIds.has(node.id);
        if (directlyAssigned > 0 && !reachable) {
          unlinkedWithActiveDirectProducts.push({
            id: node.id,
            name: node.name,
            directActiveCount: directlyAssigned,
          });
        }
        for (const child of children) inspect(child, reachable);
      };
      for (const root of tree) inspect(root, false);
      expect(
        unlinkedWithActiveDirectProducts,
        "Active products outside all displayed buyer-group links",
      ).toEqual([]);
    }, 30_000);
  },
);
