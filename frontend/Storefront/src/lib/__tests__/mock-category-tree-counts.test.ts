import { describe, expect, it } from "vitest";
import { mockApi } from "@/lib/mock-api";
import { filterNonEmptyTree } from "@/config/nav-groups";
import type { CategoryTreeNode } from "@/types/category";

describe("mock categories/tree contract", () => {
  it("returns the same subtree product counts as the mock flat API", async () => {
    const [tree, flat] = await Promise.all([
      mockApi.listCategoriesTree(),
      mockApi.listCategoriesFlat(),
    ]);
    const counts = new Map(flat.map((row) => [row.id, row.product_count]));

    let visited = 0;
    const visit = (nodes: CategoryTreeNode[]) => {
      for (const node of nodes) {
        expect(node.product_count).toBe(counts.get(node.id));
        expect(typeof node.product_count).toBe("number");
        visit(node.subcategories ?? []);
        visited++;
      }
    };
    visit(tree);
    expect(visited).toBe(flat.length);

    // Without product_count, the catalog root carousel prunes every root and
    // also hides the virtual buyer-group chooser, causing Playwright failures.
    const visibleRoots = filterNonEmptyTree(tree);
    expect(visibleRoots.length).toBeGreaterThan(0);
    expect(visibleRoots.every((root) => (root.product_count ?? 0) > 0)).toBe(true);
  });
});
