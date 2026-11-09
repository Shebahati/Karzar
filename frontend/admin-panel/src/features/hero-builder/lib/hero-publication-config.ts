import { env } from "@/config/env";

/**
 * Owner gate for Admin publication controls (publish/rollback UI).
 * Default false — production images must not expose live publish until authorized.
 * Backend `HERO_STUDIO_API_PUBLISH` remains independent and off by default.
 */
export function isHeroPublicationUiEnabled(): boolean {
  return env.HERO_STUDIO_PUBLICATION_UI;
}

export const HERO_PUBLICATION_SUCCESS_FA =
  "انتشار موفق بود. revision منتشرشده در API به‌روز شد؛ فروشگاه API-read پس از تازه‌سازی کش همان نسخه را می‌خواند.";

/** @deprecated alias — use HERO_PUBLICATION_SUCCESS_FA */
export const HERO_PUBLICATION_SUCCESS_DB_ONLY_FA = HERO_PUBLICATION_SUCCESS_FA;

export const HERO_DRAFT_NOT_LIVE_FA =
  "ذخیرهٔ پیش‌نویس فقط سرور را به‌روز می‌کند؛ فروشگاه زنده تا انتشار رسمی تغییر نمی‌کند.";
