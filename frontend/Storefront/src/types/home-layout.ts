/** Consumer types for `/home-layout.json` (mirrors admin HomeLayoutPack). */

export type BuiltInHomeSectionType =
  | "categories"
  | "discounts"
  | "bestsellers"
  | "features"
  | "trust"
  | "brands"
  | "articles"
  | "contact";

export type BuiltInHomeSection = {
  id: string;
  type: BuiltInHomeSectionType;
  enabled: boolean;
};

export type CategoryCarouselSection = {
  id: string;
  type: "category_carousel";
  enabled: boolean;
  title: string;
  subtitle?: string;
  ctaLabel?: string;
  categoryId: number;
  categorySlug?: string;
  limit?: number;
  /** Legacy packs default to category; manual displays only the published IDs. */
  selectionMode?: "category" | "manual";
  productIds?: number[];
};

export type HomeLayoutSection = BuiltInHomeSection | CategoryCarouselSection;

export type HomeLayoutPack = {
  version: 1;
  publishedAt: string | null;
  sections: HomeLayoutSection[];
};

const BUILTIN = new Set<string>([
  "categories",
  "discounts",
  "bestsellers",
  "features",
  "trust",
  "brands",
  "articles",
  "contact",
]);

/** Fail closed on malformed curator payloads; never query an unbounded ID list. */
function validPublishedProductIds(raw: unknown): number[] {
  if (!Array.isArray(raw) || raw.length > 48 || raw.length === 0) return [];
  if (raw.some((id) => !Number.isSafeInteger(id) || id <= 0)) return [];
  if (new Set(raw).size !== raw.length) return [];
  return raw;
}

/** Hardcoded fallback matching pre-CMS desktop home order. */
export function defaultHomeLayoutPack(): HomeLayoutPack {
  return {
    version: 1,
    publishedAt: null,
    sections: [
      { id: "home-categories", type: "categories", enabled: false },
      { id: "discounts", type: "discounts", enabled: true },
      { id: "bestsellers", type: "bestsellers", enabled: true },
      { id: "features", type: "features", enabled: true },
      { id: "trust", type: "trust", enabled: true },
      {
        id: "carousel-metrology",
        type: "category_carousel",
        enabled: true,
        title: "اندازه‌گیری",
        subtitle: "کولیس، میکرومتر و گیج‌های صنعتی از برندهای معتبر",
        ctaLabel: "مشاهده اندازه‌گیری",
        categoryId: 0,
        categorySlug: "andaze-giri",
        limit: 12,
      },
      {
        id: "carousel-industrial",
        type: "category_carousel",
        enabled: true,
        title: "دستگاه‌های صنعتی",
        subtitle: "ماشین‌ها و تجهیزات صنعتی برای ارتقای ظرفیت کارگاه",
        ctaLabel: "مشاهده دستگاه‌ها",
        categoryId: 0,
        categorySlug: "dastgah-sanati",
        limit: 12,
      },
      { id: "brands", type: "brands", enabled: true },
      { id: "articles", type: "articles", enabled: true },
      { id: "contact", type: "contact", enabled: true },
    ],
  };
}

export function normalizeHomeLayoutPack(raw: unknown): HomeLayoutPack {
  const fallback = defaultHomeLayoutPack();
  if (!raw || typeof raw !== "object") return fallback;
  const data = raw as Partial<HomeLayoutPack>;
  if (data.version !== 1 || !Array.isArray(data.sections) || !data.sections.length) {
    return fallback;
  }

  const sections: HomeLayoutSection[] = [];
  for (const item of data.sections) {
    if (!item || typeof item !== "object") continue;
    const s = item as Partial<HomeLayoutSection>;
    if (typeof s.id !== "string" || !s.id || typeof s.type !== "string") continue;

    if (s.type === "category_carousel") {
      sections.push({
        id: s.id,
        type: "category_carousel",
        enabled: s.enabled !== false,
        title: typeof s.title === "string" ? s.title : "",
        subtitle: typeof s.subtitle === "string" ? s.subtitle : undefined,
        ctaLabel: typeof s.ctaLabel === "string" ? s.ctaLabel : undefined,
        categoryId:
          typeof s.categoryId === "number" && Number.isFinite(s.categoryId)
            ? s.categoryId
            : 0,
        categorySlug:
          typeof s.categorySlug === "string" && s.categorySlug.trim()
            ? s.categorySlug.trim()
            : undefined,
        limit:
          typeof s.limit === "number" && s.limit > 0
            ? Math.min(48, Math.floor(s.limit))
            : 12,
        ...(s.selectionMode === "manual"
          ? {
              selectionMode: "manual" as const,
              productIds: validPublishedProductIds(s.productIds),
            }
          : {}),
      });
      continue;
    }

    if (BUILTIN.has(s.type)) {
      sections.push({
        id: s.id,
        type: s.type as BuiltInHomeSectionType,
        enabled: s.enabled !== false,
      });
    }
  }

  if (!sections.length) return fallback;

  // PR614 removed this grid from the live homepage. Legacy v1 packs have no
  // categories entry: migrate it as DISABLED so enabling Admin parity cannot
  // silently reverse the owner-approved removal. Explicit published state wins.
  if (!sections.some((section) => section.type === "categories")) {
    sections.unshift({ id: "home-categories", type: "categories", enabled: false });
  }

  return {
    version: 1,
    publishedAt:
      typeof data.publishedAt === "string" ? data.publishedAt : null,
    sections,
  };
}
