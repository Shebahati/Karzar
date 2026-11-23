import { describe, expect, it } from "vitest";
import { parseCategoryTreeResponse } from "./category-tree";
import type { CategoryTreeNode } from "@/types/category";

const root: CategoryTreeNode = {
  id: 9, name: "ماشین‌آلات", parent_id: null,
  subcategories: [{ id: 121, name: "ابزار تیزکن", parent_id: 9, subcategories: [] }],
};

describe("Admin fallback category-tree response parser", () => {
  it("accepts the public API's direct array", () => {
    expect(parseCategoryTreeResponse([root])).toEqual([root]);
  });

  it("retains support for wrapped data responses", () => {
    expect(parseCategoryTreeResponse({ data: [root] })).toEqual([root]);
  });

  it("does not silently treat malformed API data as zero categories", () => {
    expect(() => parseCategoryTreeResponse({ error: "upstream" })).toThrow();
    expect(() => parseCategoryTreeResponse(null)).toThrow();
  });
});
