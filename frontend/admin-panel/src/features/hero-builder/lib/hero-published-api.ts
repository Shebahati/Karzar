import { apiClient } from "@/lib/api-client";
import { env } from "@/config/env";

/** Redacted CMS published pointer summary (no auth tokens). */
export type HeroPublishedSummary = {
  revisionId: string;
  revisionShort: string;
  etagShort: string;
  profile: string;
  schemaVersion: number;
  publishedAt: string | null;
  packSha256Short: string | null;
  activeSlideCount: number;
  slideCount: number;
  livePublicationApiEnabled: boolean;
};

type HeroDesignedPackResponse = {
  revision_id?: string;
  etag?: string;
  profile?: string;
  schema_version?: number;
  published_at?: string;
  pack_sha256?: string | null;
  pack?: {
    slides?: Array<{ isActive?: boolean }>;
  };
};

function shortRef(value: string | undefined | null, head = 8, tail = 4): string {
  if (!value) return "—";
  if (value.length <= head + tail + 1) return value;
  return `${value.slice(0, head)}…${value.slice(-tail)}`;
}

export async function loadHeroPublishedSummary(): Promise<HeroPublishedSummary | null> {
  if (env.USE_MOCK) {
    return null;
  }
  try {
    const { data } = await apiClient.get<HeroDesignedPackResponse>("/cms/hero-design/published");
    const slides = data.pack?.slides ?? [];
    const activeSlideCount = slides.filter((s) => s.isActive !== false).length;
    return {
      revisionId: data.revision_id ?? "",
      revisionShort: shortRef(data.revision_id),
      etagShort: shortRef(data.etag),
      profile: data.profile ?? "—",
      schemaVersion: data.schema_version ?? 1,
      publishedAt: data.published_at ?? null,
      packSha256Short: data.pack_sha256 ? shortRef(data.pack_sha256, 12, 6) : null,
      activeSlideCount,
      slideCount: slides.length,
      livePublicationApiEnabled: false,
    };
  } catch {
    return null;
  }
}

export const STOREFRONT_STATIC_HERO_JSON_FA =
  "فروشگاه زنده هنوز از فایل ثابت hero-design.json در ایمیج Storefront می‌خواند — ذخیرهٔ پیش‌نویس یا انتشار API به‌تنهایی صفحهٔ اصلی را عوض نمی‌کند.";

export const HERO_PUBLISH_DISABLED_EXPLANATION_FA =
  "انتشار امن از طریق API سرور (با step-up) هنوز فعال نشده است. در این فاز فقط پیش‌نویس سرور قابل ذخیره است.";

export const HERO_PREVIEW_APPROXIMATION_FA =
  "پیش‌نمایش سازنده تقریبی است — در سایت، کمپین reborn-5 چیدمان ثابت، تصویر موبایل جدا و داک دسته زیر هیرو دارد.";
