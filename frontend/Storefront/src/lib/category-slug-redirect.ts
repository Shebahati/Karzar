import {
  resolveCategorySlugRedirect,
  resolveLegacyContentCategorySlug,
} from "@/config/category-slug-redirects";

export {
  CATEGORY_SLUG_REDIRECTS,
  resolveCategorySlugRedirect,
} from "@/config/category-slug-redirects";

export function categoryHubPath(slug: string): string {
  return `/categories/${encodeURIComponent(slug)}`;
}

/** Production-only permanent aliases; leave mock fixture slugs reachable. */
export function resolveStorefrontCategoryRedirect(slug: string, useMock: boolean): string | null {
  return resolveCategorySlugRedirect(slug) ??
    (useMock ? null : resolveLegacyContentCategorySlug(slug));
}

/** Normalize only known relative category hrefs from legacy CMS article blocks.
 *  Existing content is rendered with a direct canonical link without a DB write.
 *  Never rewrite external links or guess a destination for an unknown slug.
 */
export function canonicalArticleCategoryHref(href: string, useMock: boolean): string {
  if (useMock) return href;
  const match = href.match(/^\/categories\/([^/?#]+)([?#].*)?$/u);
  if (!match) return href;
  let slug: string;
  try {
    slug = decodeURIComponent(match[1]);
  } catch {
    return href;
  }
  const target = resolveLegacyContentCategorySlug(slug);
  return target ? categoryHubPath(target) + (match[2] ?? "") : href;
}
