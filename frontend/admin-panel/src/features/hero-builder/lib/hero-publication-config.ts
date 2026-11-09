import { env } from "@/config/env";

/**
 * Owner gate for Admin publication controls (publish/rollback UI).
 * Default false — production images must not expose live publish until authorized.
 * Backend `HERO_STUDIO_API_PUBLISH` remains independent and off by default.
 */
export function isHeroPublicationUiEnabled(): boolean {
  return env.HERO_STUDIO_PUBLICATION_UI;
}

export const HERO_PUBLICATION_SUCCESS_DB_ONLY_FA =
  "نسخه در پایگاه داده به‌روز شد. فروشگاه زنده هنوز از منبع قبلی خود می‌خواند — تغییر صفحهٔ اصلی را جداگانه تأیید کنید.";

export const HERO_STOREFRONT_UNCHANGED_FA =
  "موفقیت API انتشار به‌معنای تغییر فوری فروشگاه نیست.";
