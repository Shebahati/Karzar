import {
  FINAL_L1_CATEGORIES,
  FINAL_L1_MOCK_IDS,
  type FinalL1Category,
} from "@/config/l1-categories";
import type { CategoryTreeNode } from "@/types/category";

type Target = {
  id: number;
  slug: string;
  key?: string;
  name?: string;
};

/**
 * Production category-index destinations verified against the live API, public
 * self-canonical category pages, and current taxonomy on 2026-12-26.
 * Never infer a destination by name similarity or by a substring of a slug.
 * This map is scoped to /categories; it does not change hero or mega-menu taxonomy.
 */
const LIVE_TARGETS: Readonly<Record<string, readonly Target[]>> = {
  metrology: [
    { id: 56, slug: "اندازه-گیری-دقیق", key: "metrology-precision", name: "اندازه‌گیری دقیق" },
    { id: 81, slug: "cnc-اندازه-گیری", key: "metrology-cnc", name: "اندازه‌گیری فرز CNC" },
    { id: 87, slug: "اندازه-گیری-آزمایشگاهی", key: "metrology-laboratory", name: "اندازه‌گیری آزمایشگاهی" },
  ],
  "insert-tools": [{ id: 2, slug: "ابزار-اینسرتی" }],
  inserts: [{ id: 165, slug: "اینسرت" }],
  endmills: [{ id: 4, slug: "ابزار-انگشتی" }],
  taps: [{ id: 6, slug: "قلاویز" }],
  drills: [{ id: 5, slug: "مته" }],
  toolholders: [{ id: 1, slug: "ابزارگیر" }],
  workholding: [{ id: 8, slug: "ابزار-گیرشی" }],
  "industrial-machines": [{ id: 9, slug: "دستگاه‌های-صنعتی" }],
  "heli-coil": [{ id: 55, slug: "هلی‌کویل-(helicoil)" }],
  // No equivalent public category. Keep the missing workshop card hidden.
  "workshop-tools": [],
  lubricants: [{ id: 155, slug: "روغن-و-روانکار" }],
};

export type CategoryIndexEntry = {
  key: string;
  name: string;
  config: FinalL1Category;
  live: CategoryTreeNode;
};

export function categoryIndexCardCapacity(useMock: boolean): number {
  return useMock
    ? FINAL_L1_CATEGORIES.length
    : FINAL_L1_CATEGORIES.reduce((count, c) => count + (LIVE_TARGETS[c.key]?.length ?? 0), 0);
}

/** Match both stable ID and exact slug. Missing, empty or ambiguous targets
 * are omitted rather than replaced by a different category. Mock mode uses
 * its own documented stable IDs and original Latin slugs.
 */
export function resolveCategoryIndexEntries(
  tree: CategoryTreeNode[],
  useMock: boolean,
): CategoryIndexEntry[] {
  const byId = new Map<number, CategoryTreeNode[]>();
  const slugCounts = new Map<string, number>();
  const walk = (nodes: CategoryTreeNode[]) => {
    for (const node of nodes) {
      const matches = byId.get(node.id) ?? [];
      matches.push(node);
      byId.set(node.id, matches);
      if (node.slug) slugCounts.set(node.slug, (slugCounts.get(node.slug) ?? 0) + 1);
      walk(node.subcategories ?? []);
    }
  };
  walk(tree);

  const seenSlugs = new Set<string>();
  const seenKeys = new Set<string>();
  const entries: CategoryIndexEntry[] = [];
  for (const config of FINAL_L1_CATEGORIES) {
    const targets: readonly Target[] = useMock
      ? [{ id: FINAL_L1_MOCK_IDS[config.key], slug: config.slug }]
      : LIVE_TARGETS[config.key] ?? [];

    for (const target of targets) {
      const matches = byId.get(target.id);
      if (matches?.length !== 1) continue;
      const live = matches[0];
      const count = live.product_count ?? 0;
      const key = target.key ?? config.key;
      if (
        live.slug !== target.slug ||
        slugCounts.get(target.slug) !== 1 ||
        !Number.isFinite(count) ||
        count <= 0 ||
        seenSlugs.has(target.slug) ||
        seenKeys.has(key)
      ) continue;

      seenSlugs.add(target.slug);
      seenKeys.add(key);
      entries.push({ key, name: target.name ?? config.name, config, live });
    }
  }
  return entries;
}
