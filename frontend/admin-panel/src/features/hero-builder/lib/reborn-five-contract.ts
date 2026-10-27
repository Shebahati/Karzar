import { env } from "@/config/env";

/** Matches backend `reborn-5@v1` / PR1 schema constants. */
export const REBORN_FIVE_SLIDE_IDS = new Set([
  "slide_h01_special_offers",
  "slide_h02_measuring",
  "slide_h03_inserts",
  "slide_h04_endmills",
  "slide_h05_machines",
]);

export const REBORN_FIVE_DOCK_KEYS = new Set([
  "discounts",
  "metrology",
  "inserts",
  "endmills",
  "industrial-machines",
]);

export const REBORN_FIVE_CONTRACT_HINT_FA =
  "در پیش‌نویس سرور (reborn-5@v1) ترتیب اسلاید، تصاویر پس‌زمینه، حذف اسلاید و هویت پنج پاور داک ثابت است — فقط متن، CTA و تنظیمات مجاز را ویرایش کنید.";

/** Live API draft editing (not local mock). */
export function isServerRebornFiveDraftMode(): boolean {
  return !env.USE_MOCK;
}

export function isCanonicalRebornSlideId(slideId: string): boolean {
  return REBORN_FIVE_SLIDE_IDS.has(slideId);
}

export function isCanonicalRebornDockKey(key: string): boolean {
  return REBORN_FIVE_DOCK_KEYS.has(key);
}
