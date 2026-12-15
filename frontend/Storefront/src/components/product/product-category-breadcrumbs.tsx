import Link from "next/link";
import { ChevronLeft } from "react-iconly";
import { categoryHref } from "@/config/nav-groups";
import type { Category } from "@/types/category";
import type { CategoryBrief } from "@/types/product";

type CategoryLinkData = Pick<Category, "id" | "name" | "slug">;
type Crumb = { key: string; name: string; href: string | null };

/**
 * The hydrated PDP already knows its assigned category. Prefer that leaf's
 * identity over the optional flat category query, which can be absent, partial,
 * or stale during SSR. Only make canonical links from known slugs.
 */
export function resolveProductCategoryCrumbs(
  category: CategoryBrief | null,
  categories: readonly CategoryLinkData[],
): Crumb[] {
  if (!category) return [];

  const byId = new Map(categories.map((node) => [node.id, node]));
  const ids = category.ancestor_ids ?? [];
  const labels = (category.breadcrumb ?? []).slice(0, -1);
  const aligned = labels.length === ids.length;
  const seen = new Set([category.id]);
  const ancestors: Crumb[] = [];

  if (ids.length > 0) {
    for (const [index, id] of ids.entries()) {
      if (seen.has(id)) continue;
      seen.add(id);
      const node = byId.get(id);
      const name = node?.name ?? (aligned ? labels[index] : undefined);
      if (!name) continue;
      ancestors.push({
        key: `ancestor-${id}`,
        name,
        href: node?.slug ? categoryHref(node) : null,
      });
    }
  } else {
    // Older DTOs may provide names but no ancestor ids. Keep those names as
    // text rather than guessing a slug from the display label.
    labels.forEach((name, index) => {
      if (name) ancestors.push({ key: `label-${index}`, name, href: null });
    });
  }

  const slug = category.slug || byId.get(category.id)?.slug;
  return [
    ...ancestors,
    {
      key: `category-${category.id}`,
      name: category.name,
      href: slug ? categoryHref({ id: category.id, slug }) : null,
    },
  ];
}

/** The category portion of the PDP breadcrumb. It needs no client-side fetch. */
export function ProductCategoryBreadcrumbs({
  category,
  categories,
}: {
  category: CategoryBrief | null;
  categories: readonly CategoryLinkData[];
}) {
  const crumbs = resolveProductCategoryCrumbs(category, categories);
  const leaf = crumbs.at(-1);
  if (!leaf) return null;

  return (
    <>
      {crumbs.slice(0, -1).map((crumb) => (
        <span
          key={crumb.key}
          className="hidden items-center gap-1.5 lg:flex"
        >
          <ChevronLeft size="small" set="light" />
          {crumb.href ? (
            <Link
              href={crumb.href}
              className="transition-colors hover:text-primary"
            >
              {crumb.name}
            </Link>
          ) : crumb.name}
        </span>
      ))}
      {crumbs.length > 1 ? (
        <span
          className="inline-flex shrink-0 items-center gap-1.5 lg:hidden"
          aria-hidden
        >
          <ChevronLeft size="small" set="light" />
          <span>…</span>
        </span>
      ) : null}
      <span className="flex min-w-0 items-center gap-1.5">
        <span className="inline-flex shrink-0">
          <ChevronLeft size="small" set="light" />
        </span>
        {leaf.href ? (
          <Link
            href={leaf.href}
            className="min-w-0 truncate transition-colors hover:text-primary"
          >
            {leaf.name}
          </Link>
        ) : (
          <span className="min-w-0 truncate">{leaf.name}</span>
        )}
      </span>
    </>
  );
}
