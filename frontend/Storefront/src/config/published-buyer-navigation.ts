/**
 * Canon D1: buyer navigation is a presentation over L1 commerce roots.
 * Membership comes ONLY from the published MegamenuNavGroup.root_category_ids.
 * Child links and names come ONLY from the live commerce categories tree.
 */
import { buyerGroupHref, type BuyerNavGroup, type BuyerNavLink, type BuyerNavigationModel, type BuyerNavSection } from "@/config/buyer-navigation";
import { categoryHref, type NavGroupApiRow } from "@/config/nav-groups";
import type { CategoryTreeNode } from "@/types/category";

function visible(node: CategoryTreeNode): boolean {
  return !node.megamenu_hidden && (node.product_count ?? 0) > 0;
}

function linksInSubtree(node: CategoryTreeNode, seen: Set<number>): BuyerNavLink[] {
  if (!visible(node) || seen.has(node.id)) return [];
  seen.add(node.id);
  const link: BuyerNavLink = {
    navigationKey: `category.${node.id}`,
    categoryId: node.id,
    label: node.name,
    href: categoryHref(node),
    productCount: node.product_count ?? 0,
  };
  if (node.megamenu_as_leaf) return [link];
  return [link, ...(node.subcategories ?? []).flatMap((child) => linksInSubtree(child, seen))];
}

/** Fail visibly on stale/invalid published root memberships before rendering. */
export function validatePublishedL1Groups(
  tree: CategoryTreeNode[],
  published: NavGroupApiRow[],
  disabledRootIds: readonly number[] = [],
): string[] {
  const all = new Map<number, CategoryTreeNode>();
  const walk = (node: CategoryTreeNode) => {
    if (all.has(node.id)) return;
    all.set(node.id, node);
    for (const child of node.subcategories ?? []) walk(child);
  };
  for (const root of tree) walk(root);
  const owners = new Map<number, string>();
  const issues: string[] = [];
  for (const group of published) {
    for (const id of group.root_category_ids ?? []) {
      const category = all.get(id);
      if (!category) {
        issues.push(`گروه ${group.slug}: شناسه دسته ${id} در API وجود ندارد`);
      } else if (category.parent_id != null) {
        issues.push(`گروه ${group.slug}: شناسه ${id} ریشه L1 نیست`);
      }
      if (owners.has(id)) {
        issues.push(`شناسه ${id} هم در ${owners.get(id)} و هم در ${group.slug} آمده است`);
      } else {
        owners.set(id, group.slug);
      }
    }
  }
  for (const id of disabledRootIds) {
    const category = all.get(id);
    if (!category) {
      issues.push(`شناسهٔ غیرفعال ${id} در درخت دسته‌بندی وجود ندارد`);
    } else if (category.parent_id != null) {
      issues.push(`شناسهٔ غیرفعال ${id} ریشه L1 نیست`);
    }
    if (owners.has(id)) {
      issues.push(`ریشهٔ ${id} هم در گروه فعال ${owners.get(id)} و هم در گروه غیرفعال آمده است`);
    }
  }
  return issues;
}

/** Descendants of L1 roots are never assigned independently to presentation groups. */
export function buildPublishedBuyerNavigation(
  tree: CategoryTreeNode[],
  published: NavGroupApiRow[],
  disabledRootIds: readonly number[] = [],
): BuyerNavigationModel {
  const disabledRoots = new Set(disabledRootIds);
  const roots = new Map(tree.filter((node) => node.parent_id == null).map((node) => [node.id, node]));
  const assignedRoots = new Set<number>();
  const groups: BuyerNavGroup[] = [];

  for (const row of [...published].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)) {
    const sections: BuyerNavSection[] = [];
    const categoryIds: number[] = [];
    let productCount = 0;
    let iconCategoryId: number | null = null;
    for (const id of row.root_category_ids ?? []) {
      const root = roots.get(id);
      if (!root || !visible(root) || assignedRoots.has(id)) continue;
      assignedRoots.add(id);
      const links = linksInSubtree(root, new Set<number>());
      if (!links.length) continue;
      sections.push({
        navigationKey: `root.${root.id}`,
        label: root.name,
        links,
      });
      categoryIds.push(...links.map((link) => link.categoryId));
      productCount += root.product_count ?? 0; // API count already contains descendants
      iconCategoryId ??= root.id;
    }
    if (!sections.length) continue;
    groups.push({
      navigationKey: row.slug,
      label: row.label,
      highlight: Boolean(row.highlight),
      sections,
      categoryIds: [...new Set(categoryIds)],
      productCount,
      primaryHref: buyerGroupHref(row.slug),
      primaryCategoryId: null,
      iconCategoryId,
    });
  }

  // Existing Admin editor explicitly promises unmatched L1 roots as singleton
  // groups. This is still Canon D1: one actual commerce L1 root, never a
  // second leaf-level mapping. An intentionally all-disabled config stays empty.
  if (published.length) {
    for (const root of tree) {
      if (root.parent_id != null || !visible(root) || assignedRoots.has(root.id) || disabledRoots.has(root.id)) continue;
      const links = linksInSubtree(root, new Set<number>());
      if (!links.length) continue;
      groups.push({
        navigationKey: `root-${root.id}`,
        label: root.name,
        highlight: false,
        sections: [{ navigationKey: `root.${root.id}`, label: root.name, links }],
        categoryIds: links.map((link) => link.categoryId),
        productCount: root.product_count ?? 0,
        primaryHref: buyerGroupHref(`root-${root.id}`),
        primaryCategoryId: null,
        iconCategoryId: root.id,
      });
    }
  }
  return { groups, legacyAccess: [] };
}

/**
 * Old /catalog?buyer_group=KZ.CAT.BUYER_* bookmarks are presentation state,
 * not category URLs. Remap ONLY when exactly one current L1 group contains
 * the selected old group's real linked categories; never guess a destination.
 */
export function resolveLegacyBuyerGroupKey(
  requested: string | null,
  legacy: BuyerNavigationModel,
  published: BuyerNavigationModel,
): string | null {
  if (!requested) return null;
  if (published.groups.some((group) => group.navigationKey === requested)) return requested;
  const old = legacy.groups.find((group) => group.navigationKey === requested);
  if (!old) return null;
  const hits = published.groups.filter((group) =>
    old.categoryIds.some((id) => group.categoryIds.includes(id)));
  return hits.length === 1 ? hits[0].navigationKey : null;
}
