/**
 * Phase-1 buyer-centric commerce navigation (presentation only).
 * Group keys (KZ.CAT.BUYER_*) are not database category IDs.
 * Links resolve to existing `/categories/{slug}` routes from frozen plan IDs.
 */
import plan from "@/config/phase1-buyer-navigation.json";
import { env } from "@/config/env";
import { categoryHref } from "@/config/nav-groups";
import type { CategoryTreeNode } from "@/types/category";

type PlanNode = (typeof plan.groups_and_links)[number];
type LegacyRow = (typeof plan.legacy_access)[number];

export const BUYER_GROUP_ORDER = plan.buyer_group_order as string[];

export const EXPECTED_BUYER_GROUP_LABELS: Record<string, string> = Object.fromEntries(
  plan.groups_and_links
    .filter((n) => n.kind === "GROUP" && !n.parent_navigation_key)
    .map((n) => [n.navigation_key, n.display_name]),
);

export const EXPECTED_METROLOGY_FAMILY_LABELS: Record<string, string> = Object.fromEntries(
  plan.groups_and_links
    .filter(
      (n) =>
        n.kind === "GROUP" && n.parent_navigation_key === "KZ.CAT.BUYER_METROLOGY",
    )
    .map((n) => [n.navigation_key, n.display_name]),
);

export interface BuyerNavLink {
  navigationKey: string;
  label: string;
  href: string;
  categoryId: number;
  productCount: number;
}

export interface BuyerNavSection {
  navigationKey: string;
  label: string;
  links: BuyerNavLink[];
}

export interface BuyerNavGroup {
  /** Presentation-only key; never a database category ID. */
  navigationKey: string;
  label: string;
  highlight: boolean;
  sections: BuyerNavSection[];
  /** Real category IDs linked under this presentation group (for catalog active state). */
  categoryIds: number[];
  productCount: number;
  primaryHref: string;
  primaryCategoryId: number | null;
  iconCategoryId: number | null;
}

export interface BuyerNavigationModel {
  groups: BuyerNavGroup[];
  legacyAccess: BuyerNavLink[];
}

/** Category and ancestor flags are read from the authoritative live taxonomy.
 * A hidden parent hides its descendants; an as-leaf parent suppresses deeper links.
 * This only changes navigation, never public category URLs or product assignments.
 */
export function isNavigableBuyerCategory(
  node: CategoryTreeNode | undefined,
  byId: Map<number, CategoryTreeNode>,
): boolean {
  if (!node || (node.product_count ?? 0) <= 0) return false;
  let current: CategoryTreeNode | undefined = node;
  const seen = new Set<number>();
  while (current && !seen.has(current.id)) {
    seen.add(current.id);
    if (current.megamenu_hidden) return false;
    if (current.id !== node.id && current.megamenu_as_leaf) return false;
    current = current.parent_id == null ? undefined : byId.get(current.parent_id);
  }
  return true;
}

const nodesByKey = new Map<string, PlanNode>(
  plan.groups_and_links.map((n) => [n.navigation_key, n]),
);

/** A buyer group is a catalog presentation state, not a category filter. */
export function buyerGroupHref(navigationKey: string): string {
  return `/catalog?buyer_group=${encodeURIComponent(navigationKey)}`;
}

const childrenByParent = new Map<string, PlanNode[]>();
for (const node of plan.groups_and_links) {
  const parent = node.parent_navigation_key || "";
  const list = childrenByParent.get(parent) ?? [];
  list.push(node);
  childrenByParent.set(parent, list);
}

/** Preserve canonical old-category links inside normal buyer groups.
 * Categories 158 and 160 have exited the catalog and must stay hidden.
 */
export const RETAINED_LEGACY_GROUP_BY_ID: Readonly<Record<number, string>> = {
  47: "KZ.CAT.BUYER_CUTTING_TOOLS",
  55: "KZ.CAT.BUYER_THREAD_REPAIR",
  116: "KZ.CAT.BUYER_WORKHOLDING",
  117: "KZ.CAT.BUYER_WORKHOLDING",
  125: "KZ.CAT.BUYER_MACHINES",
  156: "KZ.CAT.BUYER_FLUIDS",
  164: "KZ.CAT.BUYER_MACHINES",
}
/** PR #598: 19 created categories, including the P3 lathe spare parts
 * and P5 industrial drill sets. Resolve only exact live name/parent/slug.
 * Never invent IDs or surface an empty category.
 */
export const PR598_LIVE_NEW_LEAVES: ReadonlyArray<{
  code: string;
  buyerGroupKey: string;
  parentCategoryId: number;
  categoryName: string;
  canonicalSlug: string;
}> = [
  { code: "CUT_ANNULAR", buyerGroupKey: "KZ.CAT.BUYER_CUTTING_TOOLS", parentCategoryId: 5, categoryName: "گردبر مگنت (Annular Cutter)", canonicalSlug: "annular-cutters" },
  { code: "CUT_COUNTERSINK", buyerGroupKey: "KZ.CAT.BUYER_CUTTING_TOOLS", parentCategoryId: 5, categoryName: "مته خزینه‌زن", canonicalSlug: "countersinks" },
  { code: "CUT_SPOT_DRILL", buyerGroupKey: "KZ.CAT.BUYER_CUTTING_TOOLS", parentCategoryId: 5, categoryName: "پیش‌مته و مته نقطه‌زن", canonicalSlug: "spot-drills" },
  { code: "TOOL_DRILL_CHUCK", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 1, categoryName: "سه‌نظام مته و دریل", canonicalSlug: "drill-chucks" },
  { code: "TOOL_DRILL_ARBOR", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 1, categoryName: "دنباله و آربور سه‌نظام مته", canonicalSlug: "drill-chuck-arbors" },
  { code: "TOOL_TAP_HOLDER", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 1, categoryName: "قلاویزگیر کامل", canonicalSlug: "tapping-holders" },
  { code: "TOOL_TAP_COLLET_HEAD", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 1, categoryName: "فشنگی، هد و متعلقات قلاویزگیر", canonicalSlug: "tapping-collets" },
  { code: "TOOL_DRILL_CHUCK_ACCESSORY", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 1, categoryName: "آچار و فک سه‌نظام مته", canonicalSlug: "drill-chuck-accessories" },
  { code: "TOOL_INDEPENDENT_C_COLLET", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "فشنگی مستقل مونو فورس", canonicalSlug: "straight-collets" },
  { code: "TOOL_COLLET_SERVICE_PART", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "مهره و آچار کلت", canonicalSlug: "er-collet-nuts-wrenches" },
  { code: "TOOL_CNC_DRILL_CHUCK", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "سه‌نظام CNC با ابزارگیر یکپارچه", canonicalSlug: "cnc-drill-chucks" },
  { code: "TOOL_NT_COLLET_HOLDER", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "فشنگی‌گیر NT", canonicalSlug: "nt-collet-holders" },
  { code: "TOOL_FACE_MILL_HOLDER", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "کف‌تراش‌گیر CNC", canonicalSlug: "cnc-face-mill-holders" },
  { code: "TOOL_PULL_STUD_ACCESSORY", buyerGroupKey: "KZ.CAT.BUYER_TOOLHOLDING", parentCategoryId: 12, categoryName: "ابزار و متعلقات پولستاد", canonicalSlug: "pull-stud-holder-tools" },
  { code: "IND_MACHINE_COOLANT_NOZZLE", buyerGroupKey: "KZ.CAT.BUYER_MACHINES", parentCategoryId: 163, categoryName: "نازل خنک‌کار دستگاه", canonicalSlug: "machine-coolant-nozzles" },
  { code: "MAG_DRILL_PILOT_PINS", buyerGroupKey: "KZ.CAT.BUYER_MACHINES", parentCategoryId: 163, categoryName: "پین راهنمای گردبر مگنت", canonicalSlug: "mag-drill-pilot-pins" },
  { code: "IND_CLEANER", buyerGroupKey: "KZ.CAT.BUYER_FLUIDS", parentCategoryId: 154, categoryName: "شوینده و پاک‌کننده صنعتی", canonicalSlug: "industrial-cleaners" },
  { code: "OEM_LATHE_CHUCK_SPARES", buyerGroupKey: "KZ.CAT.BUYER_WORKHOLDING", parentCategoryId: 114, categoryName: "قطعات یدکی سه‌نظام تراش", canonicalSlug: "lathe-chuck-spare-parts" },
  { code: "CUT_INDUSTRIAL_DRILL_SETS", buyerGroupKey: "KZ.CAT.BUYER_CUTTING_TOOLS", parentCategoryId: 5, categoryName: "ست مته صنعتی", canonicalSlug: "industrial-drill-bit-sets" },
];

function supplementApprovedLegacy9Leaves(
  groupKey: string,
  sections: BuyerNavSection[],
  byId: Map<number, CategoryTreeNode>,
): BuyerNavSection[] {
  const occupied = new Set(sections.flatMap((section) => section.links.map((link) => link.categoryId)));
  const links: BuyerNavLink[] = [];
  for (const spec of PR598_LIVE_NEW_LEAVES) {
    if (spec.buyerGroupKey !== groupKey) continue;
    const matches = [...byId.values()].filter((cat) =>
      cat.parent_id === spec.parentCategoryId &&
      cat.name === spec.categoryName &&
      cat.slug === spec.canonicalSlug &&
      isNavigableBuyerCategory(cat, byId),
    );
    if (matches.length !== 1) continue; // no ambiguous, guessed or duplicate links
    const cat = matches[0];
    if (occupied.has(cat.id)) continue;
    occupied.add(cat.id);
    links.push({
      navigationKey: `pr598.live.category.${cat.id}`,
      label: cat.name,
      href: categoryHref(cat),
      categoryId: cat.id,
      productCount: cat.product_count ?? 0,
    });
  }
  return links.length ? [...sections, {
    navigationKey: `${groupKey}.__pr598_live_leaves`,
    label: "",
    links,
  }] : sections;
}

/** A populated retained category belongs to its approved buyer group.
 * Keep the actual API slug and deduplicate against existing group links.
 */
/** Integrate retained and structural category links into existing navigation sections.
 * Never introduce a generic pseudo-category heading such as "related categories".
 * Keep the original category ID, slug and SEO route. 
 */
function mergeLinksIntoBuyerSections(
  groupKey: string,
  sections: BuyerNavSection[],
  placements: Array<{ link: BuyerNavLink; preferredSectionKey?: string }>,
): BuyerNavSection[] {
  if (placements.length === 0) return sections;
  const merged = sections.map((section) => ({ ...section, links: [...section.links] }));
  const occupied = new Set(merged.flatMap((section) =>
    section.links.map((link) => link.categoryId),
  ));
  for (const { link, preferredSectionKey } of placements) {
    if (occupied.has(link.categoryId)) continue;
    let section = preferredSectionKey
      ? merged.find((entry) => entry.navigationKey === preferredSectionKey)
      : undefined;
    if (!section) {
      section = merged.find((entry) => entry.navigationKey === `${groupKey}.__direct`);
    }
    if (!section) {
      section = { navigationKey: `${groupKey}.__direct`, label: "", links: [] };
      merged.unshift(section);
    }
    section.links.push(link);
    occupied.add(link.categoryId);
  }
  return merged;
}
function supplementRetainedLegacyLinks(
  groupKey: string,
  sections: BuyerNavSection[],
  byId: Map<number, CategoryTreeNode>,
): BuyerNavSection[] {
  const occupied = new Set(sections.flatMap((section) =>
    section.links.map((link) => link.categoryId),
  ));
  const links: BuyerNavLink[] = [];
  for (const row of plan.legacy_access as LegacyRow[]) {
    if (RETAINED_LEGACY_GROUP_BY_ID[row.category_id] !== groupKey) continue;
    const cat = byId.get(row.category_id);
    if (!cat || !isNavigableBuyerCategory(cat, byId) || occupied.has(cat.id)) continue;
    occupied.add(cat.id);
    links.push({
      navigationKey: `retained.category.${cat.id}`,
      label: cat.name || row.name,
      href: categoryHref(cat),
      categoryId: cat.id,
      productCount: cat.product_count ?? 0,
    });
  }
  return mergeLinksIntoBuyerSections(groupKey, sections, links.map((link) => ({
    link,
    preferredSectionKey: link.categoryId === 47
      ? "KZ.CAT.CUTTING_FAMILY_DRILLS"
      : undefined,
  })));
}

/** Structural parent hubs that still contain products assigned directly to them.
 * These IDs are absent from the frozen 109 category-link plan; without the
 * parent hub, those direct products cannot be reached through the mega-menu.
 * Show only when subtree count exceeds the sum of immediate child subtrees.
 */
export const DIRECT_PRODUCT_PARENT_GROUP_BY_ID: Readonly<Record<number, string>> = {
  4: "KZ.CAT.BUYER_CUTTING_TOOLS",
  1: "KZ.CAT.BUYER_TOOLHOLDING",
  154: "KZ.CAT.BUYER_FLUIDS",
  5: "KZ.CAT.BUYER_CUTTING_TOOLS",
};

function supplementDirectProductParentHubs(
  groupKey: string,
  sections: BuyerNavSection[],
  byId: Map<number, CategoryTreeNode>,
): BuyerNavSection[] {
  const occupied = new Set(sections.flatMap((section) =>
    section.links.map((link) => link.categoryId),
  ));
  const links: BuyerNavLink[] = [];
  for (const [rawId, targetGroup] of Object.entries(DIRECT_PRODUCT_PARENT_GROUP_BY_ID)) {
    if (targetGroup !== groupKey) continue;
    const categoryId = Number(rawId);
    const cat = byId.get(categoryId);
    if (!cat || !isNavigableBuyerCategory(cat, byId) || occupied.has(categoryId)) continue;
    const subtreeCount = cat.product_count ?? 0;
    const childSubtreeCount = (cat.subcategories ?? []).reduce(
      (sum, child) => sum + (child.product_count ?? 0), 0,
    );
    const directlyAssigned = subtreeCount - childSubtreeCount;
    if (directlyAssigned <= 0) continue;
    occupied.add(categoryId);
    links.push({
      navigationKey: `direct-parent.category.${categoryId}`,
      label: cat.name,
      href: categoryHref(cat),
      categoryId,
      productCount: subtreeCount,
    });
  }
  return mergeLinksIntoBuyerSections(groupKey, sections, links.map((link) => ({
    link,
    preferredSectionKey: link.categoryId === 4
      ? "KZ.CAT.CUTTING_FAMILY_ENDMILLS"
      : link.categoryId === 5
        ? "KZ.CAT.CUTTING_FAMILY_DRILLS"
        : undefined,
  })));
}
/** Mock/E2E: stub plan category IDs missing from in-memory tree (no production fiction). */
function augmentTreeFromPlan(tree: CategoryTreeNode[]): CategoryTreeNode[] {
  if (!env.USE_MOCK) return tree;
  const byId = flattenCategoryTree(tree);
  const extras: CategoryTreeNode[] = [];
  for (const node of plan.groups_and_links) {
    if (node.kind !== "EXISTING_CATEGORY_LINK" || node.source_category_id == null) continue;
    if (byId.has(node.source_category_id)) continue;
    const slug =
      node.source_href?.replace(/^\/categories\//, "") ??
      `category-${node.source_category_id}`;
    extras.push({
      id: node.source_category_id,
      name: node.display_name,
      slug,
      parent_id: null,
      product_count: 1,
      subcategories: [],
    });
  }
  for (const row of plan.legacy_access as LegacyRow[]) {
    if (byId.has(row.category_id)) continue;
    extras.push({
      id: row.category_id,
      name: row.name,
      slug: row.slug,
      parent_id: row.parent_id,
      product_count: row.baseline_product_count ?? 1,
      subcategories: [],
    });
  }
  return extras.length ? [...tree, ...extras] : tree;
}

export function flattenCategoryTree(
  tree: CategoryTreeNode[],
): Map<number, CategoryTreeNode> {
  const map = new Map<number, CategoryTreeNode>();
  const walk = (node: CategoryTreeNode) => {
    map.set(node.id, node);
    for (const child of node.subcategories ?? []) walk(child);
  };
  for (const root of tree) walk(root);
  return map;
}

function resolvePlanLink(
  node: PlanNode,
  byId: Map<number, CategoryTreeNode>,
): BuyerNavLink | null {
  const cid = node.source_category_id;
  if (cid == null) return null;
  const cat = byId.get(cid);
  if (!cat || !isNavigableBuyerCategory(cat, byId)) return null;
  const count = cat.product_count ?? 0;
  return {
    navigationKey: node.navigation_key,
    // Category names are authored in Admin. Frozen plan labels must not override them.
    label: cat.name,
    href: categoryHref(cat),
    categoryId: cid,
    productCount: count,
  };
}

function descendantLinks(parentKey: string, byId: Map<number, CategoryTreeNode>): BuyerNavLink[] {
  const out: BuyerNavLink[] = [];
  const stack = [...(childrenByParent.get(parentKey) ?? [])];
  while (stack.length) {
    const node = stack.pop()!;
    if (node.kind === "EXISTING_CATEGORY_LINK") {
      const link = resolvePlanLink(node, byId);
      if (link) out.push(link);
    }
    // Real category links can themselves contain child category links in the plan.
    // Traverse all nodes, not only GROUP nodes, so nested categories stay visible.
    stack.push(...(childrenByParent.get(node.navigation_key) ?? []));
  }
  return out.sort((a, b) => b.productCount - a.productCount || a.categoryId - b.categoryId);
}

function sectionsForBuyerGroup(
  groupKey: string,
  byId: Map<number, CategoryTreeNode>,
): BuyerNavSection[] {
  const children = childrenByParent.get(groupKey) ?? [];
  const sections: BuyerNavSection[] = [];
  const flatLinks: BuyerNavLink[] = [];

  for (const child of children) {
    if (child.kind === "EXISTING_CATEGORY_LINK") {
      const link = resolvePlanLink(child, byId);
      if (link) flatLinks.push(link);
      // Direct category links can be parents of additional real categories.
      flatLinks.push(...descendantLinks(child.navigation_key, byId));
      continue;
    }
    const links = descendantLinks(child.navigation_key, byId);
    if (links.length === 0) continue;
    sections.push({
      navigationKey: child.navigation_key,
      label: child.display_name,
      links,
    });
  }

  if (flatLinks.length) {
    sections.unshift({
      navigationKey: `${groupKey}.__direct`,
      label: "",
      links: flatLinks.sort(
        (a, b) => b.productCount - a.productCount || a.categoryId - b.categoryId,
      ),
    });
  }

  return sections;
}

/**
 * The live API's product_count is already a SUBTREE total. Buyer groups can link
 * both a parent category and its children, so a naive sum double-counts items.
 * Count only outermost linked subtrees; products have one primary category_id.
 */
export function countDistinctLinkedSubtrees(
  categoryIds: number[],
  byId: Map<number, CategoryTreeNode>,
): number {
  const selected = new Set(categoryIds);
  let total = 0;
  for (const id of selected) {
    const node = byId.get(id);
    if (!node) continue;
    let parentId = node.parent_id;
    const seen = new Set<number>([id]);
    let coveredByAncestor = false;
    while (parentId != null && !seen.has(parentId)) {
      if (selected.has(parentId)) {
        coveredByAncestor = true;
        break;
      }
      seen.add(parentId);
      parentId = byId.get(parentId)?.parent_id ?? null;
    }
    if (!coveredByAncestor) total += node.product_count ?? 0;
  }
  return total;
}

function pickPrimary(sections: BuyerNavSection[]): BuyerNavLink | null {
  let best: BuyerNavLink | null = null;
  for (const section of sections) {
    for (const link of section.links) {
      if (!best || link.productCount > best.productCount) best = link;
    }
  }
  return best;
}

export function buildBuyerNavigation(tree: CategoryTreeNode[]): BuyerNavigationModel {
  const mergedTree = augmentTreeFromPlan(tree);
  // With a missing live API tree, do not present the seven planned groups as
  // if they contained actual browsable products. Mock mode is augmented above.
  if (mergedTree.length === 0) return { groups: [], legacyAccess: [] };
  const byId = flattenCategoryTree(mergedTree);
  const groups: BuyerNavGroup[] = [];

  for (const key of BUYER_GROUP_ORDER) {
    const meta = nodesByKey.get(key);
    if (!meta) continue;
    let sections = sectionsForBuyerGroup(key, byId);
    sections = supplementRetainedLegacyLinks(key, sections, byId);
    sections = supplementApprovedLegacy9Leaves(key, sections, byId);
    sections = supplementDirectProductParentHubs(key, sections, byId);
    const categoryIds = [
      ...new Set(sections.flatMap((s) => s.links.map((l) => l.categoryId))),
    ];
    const productCount = countDistinctLinkedSubtrees(categoryIds, byId);
    const primary = pickPrimary(sections);
    groups.push({
      navigationKey: key,
      label: meta.display_name,
      highlight: key === "KZ.CAT.BUYER_METROLOGY",
      sections,
      categoryIds,
      productCount,
      // A group must not impersonate its most-populous real category.
      // The actual category_id is only applied after the buyer selects a link.
      primaryHref: buyerGroupHref(key),
      primaryCategoryId: primary?.categoryId ?? null,
      iconCategoryId: primary?.categoryId ?? null,
    });
  }

  const legacyAccess: BuyerNavLink[] = (plan.legacy_access as LegacyRow[])
    .map((row) => {
      const cat = byId.get(row.category_id);
      if (!cat || !isNavigableBuyerCategory(cat, byId)) return null;
      return {
        navigationKey: `legacy.category.${row.category_id}`,
        label: cat.name,
        href: categoryHref(cat),
        categoryId: row.category_id,
        productCount: cat.product_count ?? 0,
      };
    })
    .filter((x): x is BuyerNavLink => Boolean(x));

  return { groups, legacyAccess };
}

export function filterBuyerNavigationByQuery(
  model: BuyerNavigationModel,
  activeGroupKey: string,
  query: string,
): BuyerNavGroup | null {
  const group = model.groups.find((g) => g.navigationKey === activeGroupKey);
  if (!group) return null;
  const q = query.trim().toLowerCase();
  if (!q) return group;
  const sections = group.sections
    .map((section) => ({
      ...section,
      links: section.links.filter((l) => l.label.toLowerCase().includes(q)),
    }))
    .filter((s) => s.links.length > 0);
  return { ...group, sections };
}
