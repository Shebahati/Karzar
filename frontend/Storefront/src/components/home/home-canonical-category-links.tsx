import Link from "next/link";
import { Container } from "@/components/ui/container";
import type { CategoryTreeNode } from "@/types/category";

/**
 * Step 38: a compact, server-rendered route into important LIVE category hubs.
 * These slugs originated in the 2026-12-01 sitemap/GSC review. Always resolve
 * them against the server-fetched category tree: never emit guessed URL slugs
 * or a link to a currently empty subtree. The buyer-group navigation remains
 * unchanged. HTML source must contain regular <a href> anchors.
 *
 * Actual indexability must still be verified in deployed HTTP responses.
 */
const CATEGORY_SLUG_ORDER = [
  "انواع-کولیس",
  "انواع-میکرومتر",
  "ساعت-اندیکاتور",
  "ارتفاع-سنج",
  "خط-کش",
  "انواع-گیج",
  "مته",
  "قلاویز",
  "اینسرت-تراش-cnc",
  "دستگاه‌های-صنعتی",
] as const;

type CanonicalHub = { id: number; slug: string; name: string };

function hasListedProducts(node: CategoryTreeNode): boolean {
  // CategoryHubPage rejects hubs whose own product_count is zero.
  // Descendant-only counts must not make us link to a potential 404.
  const count = node.product_count ?? 0;
  return Number.isFinite(count) && count > 0;
}

/** Pure selector shared with tests; no API/network access and no guessed paths. */
export function selectHomeCanonicalCategoryLinks(
  tree: CategoryTreeNode[],
): CanonicalHub[] {
  const bySlug = new Map<string, CategoryTreeNode>();
  const visit = (nodes: CategoryTreeNode[]) => {
    for (const node of nodes) {
      if (node.slug && !bySlug.has(node.slug)) bySlug.set(node.slug, node);
      visit(node.subcategories ?? []);
    }
  };
  visit(tree);

  const selected: CanonicalHub[] = [];
  for (const slug of CATEGORY_SLUG_ORDER) {
    const node = bySlug.get(slug);
    if (!node || !node.slug || !hasListedProducts(node)) continue;
    selected.push({ id: node.id, slug: node.slug, name: node.name });
  }
  return selected;
}

export function HomeCanonicalCategoryLinks({
  initialTree,
}: {
  initialTree: CategoryTreeNode[];
}) {
  const links = selectHomeCanonicalCategoryLinks(initialTree);
  if (links.length === 0) return null;

  return (
    <nav
      aria-label="دسترسی به دسته‌بندی‌های ابزار صنعتی"
      data-testid="home-canonical-category-links"
      className="bg-background pb-10 md:pb-14"
    >
      <Container>
        <h2 className="mb-4 text-base font-bold text-foreground sm:text-lg">
          دسترسی سریع به دسته‌بندی‌های پرکاربرد
        </h2>
        <ul className="flex flex-wrap gap-2.5">
          {links.map((hub) => (
            <li key={hub.id}>
              <Link
                href={`/categories/${hub.slug}`}
                className="inline-flex min-h-10 items-center rounded-xl border border-border/70 bg-card px-3.5 py-2 text-sm font-medium text-foreground transition-colors hover:border-primary/40 hover:text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              >
                {hub.name}
              </Link>
            </li>
          ))}
        </ul>
      </Container>
    </nav>
  );
}
