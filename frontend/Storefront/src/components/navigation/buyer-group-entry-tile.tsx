"use client";

import Link from "next/link";
import type { BuyerNavGroup } from "@/config/buyer-navigation";
import { resolveCategoryImage } from "@/lib/category-images";
import type { CategoryTreeNode } from "@/types/category";

export function findCategoryInTree(
  tree: CategoryTreeNode[],
  categoryId: number | null,
): CategoryTreeNode | null {
  if (categoryId == null) return null;
  const stack = [...tree];
  while (stack.length) {
    const node = stack.pop()!;
    if (node.id === categoryId) return node;
    stack.push(...(node.subcategories ?? []));
  }
  return null;
}

export function buyerGroupImage(
  tree: CategoryTreeNode[],
  group: BuyerNavGroup,
): string | undefined {
  const node = findCategoryInTree(tree, group.iconCategoryId);
  if (!node) return undefined;
  return resolveCategoryImage(node) ?? undefined;
}
