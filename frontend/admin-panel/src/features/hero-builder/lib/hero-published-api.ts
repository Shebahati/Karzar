import { apiClient } from "@/lib/api-client";
import { env } from "@/config/env";

import { heroPublicationMockListRevisions, heroPublicationMockPublishedPointer } from "./hero-publication-mock";

/** Redacted CMS published pointer summary (no auth tokens). */
export type HeroPublishedSummary = {
  revisionId: string;
  revisionShort: string;
  etagShort: string;
  profile: string;
  schemaVersion: number;
  publishedAt: string | null;
  publishComment: string | null;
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

async function resolvePublishComment(revisionId: string): Promise<string | null> {
  try {
    const { items } = await import("./hero-publication-api").then((m) => m.listHeroRevisions(50, 0));
    return items.find((r) => r.id === revisionId)?.publish_comment ?? null;
  } catch {
    return null;
  }
}

export async function loadHeroPublishedSummary(): Promise<HeroPublishedSummary | null> {
  if (env.USE_MOCK) {
    const pointer = heroPublicationMockPublishedPointer();
    const revisions = heroPublicationMockListRevisions();
    const comment =
      revisions.items.find((r) => r.id === pointer.revision_id)?.publish_comment ?? pointer.publish_comment;
    return {
      revisionId: pointer.revision_id,
      revisionShort: shortRef(pointer.revision_id),
      etagShort: shortRef(pointer.etag),
      profile: "reborn-5@v1",
      schemaVersion: 1,
      publishedAt: pointer.published_at,
      publishComment: comment,
      packSha256Short: shortRef("sha-r0", 12, 6),
      activeSlideCount: 5,
      slideCount: 5,
      livePublicationApiEnabled: false,
    };
  }
  try {
    const { data } = await apiClient.get<HeroDesignedPackResponse>("/cms/hero-design/published");
    const slides = data.pack?.slides ?? [];
    const activeSlideCount = slides.filter((s) => s.isActive !== false).length;
    const publishComment = data.revision_id ? await resolvePublishComment(data.revision_id) : null;
    return {
      revisionId: data.revision_id ?? "",
      revisionShort: shortRef(data.revision_id),
      etagShort: shortRef(data.etag),
      profile: data.profile ?? "—",
      schemaVersion: data.schema_version ?? 1,
      publishedAt: data.published_at ?? null,
      publishComment,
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
  "ذخیرهٔ پیش‌نویس فروشگاه را عوض نمی‌کند. انتشار، revision منتشرشده را در API ثبت می‌کند؛ فروشگاه API-read (نه فایل استاتیک) همان revision را پس از تازه‌سازی کش از GET /storefront/hero-design می‌خواند.";

export const HERO_PUBLISH_DISABLED_EXPLANATION_FA =
  "کنترل‌های انتشار در این محیط پنهان است. پیش‌نویس سرور قابل ذخیره است؛ انتشار زنده نیازمند HERO_STUDIO_API_PUBLISH روی API و فعال‌سازی UI است.";

export const HERO_PUBLISH_UI_TEST_ENV_FA =
  "کنترل‌های انتشار در پنل فعال است؛ برای cutover واقعی باید HERO_STUDIO_API_PUBLISH=1 روی API و فروشگاه در حالت API-read باشد.";

export const HERO_PREVIEW_APPROXIMATION_FA =
  "پیش‌نمایش سازنده تقریبی است — در سایت، کمپین reborn-5 چیدمان ثابت، تصویر موبایل جدا و داک دسته زیر هیرو دارد.";
