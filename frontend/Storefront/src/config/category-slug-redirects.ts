/**
 * Permanent 301 redirects for renamed category slugs (taxonomy migration).
 * Keys and values are URL path segments (decoded slug), not full paths.
 */
export const CATEGORY_SLUG_REDIRECTS: Readonly<Record<string, string>> = {
  // R81 / same-category-ID historical aliases (IDs 39, 41, 125).
  "انگشتی-پخ-زن(45-درجه-و-60-درجه)": "انگشتی-پخ-زن", // category 39
  "مته-کارباید(الماس)": "مته-کارباید", // category 41
  "دستگاه-کُر-گیری-(کُر-دریل)": "دستگاه-کُر-گیری", // category 125
  // W05 M06 / #719: equivalent parent/child hubs; retain category ID 162.
  "مولتی-اسپیندل-2": "مولتی-اسپیندل",
};

export function resolveCategorySlugRedirect(slug: string): string | null {
  const trimmed = slug.trim();
  if (!trimmed) return null;
  return Object.prototype.hasOwnProperty.call(CATEGORY_SLUG_REDIRECTS, trimmed)
    ? CATEGORY_SLUG_REDIRECTS[trimmed]
    : null;
}
