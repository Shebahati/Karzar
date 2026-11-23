import { FINAL_L1_CATEGORIES } from "@/config/l1-categories";
import type { CategoryCarouselSection } from "@/types/home-layout";
import type { CategoryTreeNode } from "@/types/category";

function normalize(s: string): string {
  return s.trim().replace(/\u200c/g, "").replace(/ي/g, "ی").replace(/ك/g, "ک").toLowerCase();
}

function flatten(nodes: CategoryTreeNode[]): CategoryTreeNode[] {
  return nodes.flatMap((node) => [node, ...flatten(node.subcategories ?? [])]);
}

/**
 * Resolve a published carousel to exactly one live category. A positive ID is
 * authoritative: an obsolete ID must never silently fall back to a similarly
 * named, potentially unrelated category. Slug/alias matching is only for
 * pre-existing v1 layout seeds with categoryId=0.
 */
export function resolveCarouselCategory(
  tree: CategoryTreeNode[],
  section: CategoryCarouselSection,
): CategoryTreeNode | undefined {
  const all = flatten(tree);
  if (section.categoryId > 0) {
    return all.find((node) => node.id === section.categoryId);
  }

  const slug = normalize(section.categorySlug ?? "");
  if (!slug) return undefined;

  const slugMatches = all.filter((node) => normalize(node.slug ?? "") === slug);
  if (slugMatches.length === 1) return slugMatches[0];
  if (slugMatches.length > 1) return undefined;

  const def = FINAL_L1_CATEGORIES.find((item) => normalize(item.slug) === slug);
  if (!def) return undefined;
  // Prefer one unambiguous exact canonical name before trying legacy aliases.
  const nameMatches = all.filter((node) => normalize(node.name) === normalize(def.name));
  if (nameMatches.length === 1) return nameMatches[0];
  if (nameMatches.length > 1) return undefined;

  const aliases = new Set(def.aliases.map(normalize));
  const matches = all.filter((node) => aliases.has(normalize(node.name)));
  return matches.length === 1 ? matches[0] : undefined;
}
