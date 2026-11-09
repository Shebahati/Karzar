import { ApiError } from "@/lib/api-client";

export type HeroPublicationErrorKind =
  | "auth"
  | "forbidden"
  | "step_up"
  | "stale"
  | "validation"
  | "network"
  | "unknown";

export function classifyHeroPublicationError(err: unknown): HeroPublicationErrorKind {
  if (!(err instanceof ApiError)) {
    return "unknown";
  }
  if (err.status === 401) return "auth";
  if (err.status === 403) {
    if (err.code === "STEP_UP_REQUIRED" || err.code === "STEP_UP_MISMATCH") return "step_up";
    return "forbidden";
  }
  if (err.status === 409) return "stale";
  if (err.status === 412) return "stale";
  if (err.status === 422) return "validation";
  if (err.status === 0) return "network";
  return "unknown";
}

export function heroPublicationErrorMessageFa(err: unknown): string {
  const kind = classifyHeroPublicationError(err);
  if (!(err instanceof ApiError)) {
    return "عملیات انتشار ناموفق بود.";
  }
  switch (kind) {
    case "auth":
      return "نشست منقضی شده — دوباره وارد شوید.";
    case "step_up":
      return err.code === "STEP_UP_MISMATCH"
        ? "توکن تأیید مرحله‌دوم با کاربر فعلی مطابقت ندارد."
        : "برای انتشار یا بازگشت به نسخه قبل، تأیید مرحله‌دوم (PIN) لازم است.";
    case "forbidden":
      if (err.fieldErrors.HERO_STUDIO_API_PUBLISH) {
        return "انتشار API در سرور غیرفعال است (HERO_STUDIO_API_PUBLISH).";
      }
      return err.message || "دسترسی به انتشار مجاز نیست.";
    case "stale":
      return err.status === 412
        ? "پیش‌نویس روی سرور عوض شده — بارگذاری مجدد و دوباره تلاش کنید."
        : "نسخهٔ منتشرشده عوض شده — صفحه را به‌روز کنید و دوباره تلاش کنید.";
    case "validation":
      return Object.values(err.fieldErrors)[0] ?? err.message ?? "اعتبارسنجی سرور ناموفق بود.";
    case "network":
      return "ارتباط با سرور برقرار نشد.";
    default:
      return err.message || "عملیات انتشار ناموفق بود.";
  }
}
