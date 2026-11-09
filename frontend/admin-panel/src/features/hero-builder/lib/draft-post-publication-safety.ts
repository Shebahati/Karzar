export type DraftSaveBlockReason =
  | "server_revision_advanced"
  | "post_publication_sync_failed";

export type DraftPublicationSyncResult =
  | { kind: "reloaded" }
  | { kind: "etag_blocked"; saveBlocked: true }
  | { kind: "failed"; message: string };

export const DRAFT_SAVE_BLOCK_MESSAGES_FA: Record<DraftSaveBlockReason, string> = {
  server_revision_advanced:
    "پس از انتشار یا بازگشت نسخه، پیش‌نویس سرور به‌روز شده است. تغییرات محلی شما حفظ شده‌اند؛ تا «بارگذاری مجدد از سرور» یا «حذف تغییرات محلی»، ذخیرهٔ پیش‌نویس غیرفعال است.",
  post_publication_sync_failed:
    "همگام‌سازی پیش‌نویس پس از انتشار/بازگشت ناموفق بود. ETag سرور نامشخص است — ذخیره غیرفعال است تا بارگذاری مجدد از سرور انجام شود.",
};
