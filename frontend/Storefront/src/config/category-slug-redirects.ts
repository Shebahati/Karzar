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

/** Step 37: live legacy-content URLs with verified equivalent search intent.
 * Keep separate from same-ID taxonomy renames: mock taxonomy uses Latin slugs.
 */
export const LEGACY_CONTENT_CATEGORY_SLUGS: Readonly<Record<string, string>> = {
  "abzar-gireshi": "ابزار-گیرشی", // live category 8
  "abzargir": "ابزارگیر", // live category 1
  "abzargir-تراش-cnc": "ابزارگیر-تراش-cnc", // live category 18
  "abzargir-فرز-cnc": "ابزارگیر-فرز-cnc", // live category 12
  "andaze-giri-azmayeshgahi": "اندازه-گیری-آزمایشگاهی", // live category 87
  "andaze-giri-cnc": "cnc-اندازه-گیری", // live category 81
  "andaze-giri-daghigh": "اندازه-گیری-دقیق", // live category 56
  "ghalaviz": "قلاویز", // live category 6
  "ghalaviz-ماشینی-صاف": "قلاویز-ماشینی-صاف", // live category 49
  "heli-coil": "هلی‌کویل-(helicoil)", // live category 55
  "insert": "اینسرت", // live category 165
  "insert-تراش-cnc": "اینسرت-تراش-cnc", // live category 166
  // Owner-approved Step 37 closeout: deleted «استاندارد — Parent» padding
  // leaves remap to the live parent hub. Exact aliases only.
  // dastgah-sanati is intentionally omitted and must remain HTTP 404.
  "دستگاه-ابزار-تیزکن-عمومی": "دستگاه-ابزار-تیزکن", // historical 149 → live 121
  "هلیکویل-helicoil-عمومی": "هلی‌کویل-(helicoil)", // historical 148 → live 55
  "اینسرت-فرز-cnc-عمومی": "اینسرت-فرز-cnc", // historical 127 → live 168
  "حدیده-عمومی": "حدیده", // historical 147 → live 54
  "دستگاه-اسپارک-پرتابل-عمومی": "دستگاه-اسپارک-پرتابل", // historical 152 → live 124
  "دستگاه-دریل-مگنت-عمومی": "دستگاه-دریل-مگنت", // historical 151 → live 123
  "قلاویز-دستی-عمومی": "قلاویز-دستی", // historical 143 → live 50
  "مته-مرغک-عمومی": "مته-مرغک", // historical 139 → live 46
  "مته-کاربایدالماس-عمومی": "مته-کارباید", // historical 134 → live 41
};

export function resolveLegacyContentCategorySlug(slug: string): string | null {
  return Object.prototype.hasOwnProperty.call(LEGACY_CONTENT_CATEGORY_SLUGS, slug)
    ? LEGACY_CONTENT_CATEGORY_SLUGS[slug]
    : null;
}
