import { FINAL_L1_CATEGORIES, type FinalL1Category } from "@/config/l1-categories";
import type { CategoryTreeNode } from "@/types/category";

function normalize(s: string): string {
  return s
    .trim()
    .replace(/\u200c/g, "")
    .replace(/ي/g, "ی")
    .replace(/ك/g, "ک")
    .toLowerCase();
}

function findLiveRoot(
  tree: CategoryTreeNode[],
  name: string,
  aliases: string[],
  slug: string,
): CategoryTreeNode | undefined {
  const names = new Set([name, ...aliases].map(normalize));
  const slugN = normalize(slug);
  return tree.find((r) => {
    const n = normalize(r.name);
    const s = normalize(r.slug ?? "");
    return (
      names.has(n) ||
      aliases.some((a) => n.includes(normalize(a))) ||
      (s.length > 0 && (s === slugN || s.includes(slugN) || slugN.includes(s)))
    );
  });
}

/** Heli-coil is now a child of taps in live taxonomy. Only use an exact
 * known name/slug match; do not map the workshop-tools card to an unrelated hub.
 */
function findExactCategory(tree: CategoryTreeNode[], c: FinalL1Category): CategoryTreeNode | undefined {
  const names = new Set([c.name, ...c.aliases].map(normalize));
  const exactSlug = normalize(c.slug);
  for (const node of tree) {
    if (names.has(normalize(node.name)) || normalize(node.slug ?? "") === exactSlug) return node;
    const nested = findExactCategory(node.subcategories ?? [], c);
    if (nested) return nested;
  }
  return undefined;
}

export function resolveCategoryIndexEntries(tree: CategoryTreeNode[]): { config: FinalL1Category; live: CategoryTreeNode }[] {
  return FINAL_L1_CATEGORIES.flatMap((config) => {
    const live =
      config.key === "heli-coil"
        ? findExactCategory(tree, config)
        : config.key === "workshop-tools"
          ? findExactCategory(tree, config)
          : findLiveRoot(tree, config.name, config.aliases, config.slug);
    if (!live?.slug || (live.product_count ?? 0) <= 0) return [];
    return [{ config, live }];
  });
}
