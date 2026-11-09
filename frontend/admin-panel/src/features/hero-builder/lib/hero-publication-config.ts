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
  "انتشار موفق بود. فروشگاه در حالت API-read همان revision منتشرشده را از API می‌خواند.";

/** @deprecated alias — use HERO_PUBLICATION_SUCCESS_FA */
export const HERO_PUBLICATION_SUCCESS_DB_ONLY_FA = HERO_PUBLICATION_SUCCESS_FA;

export const HERO_DRAFT_NOT_LIVE_FA =
  "پیش‌نویس ذخیره‌شده روی فروشگاه زنده دیده نمی‌شود تا انتشار رسمی انجام شود.";
