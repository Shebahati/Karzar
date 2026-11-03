import { ApiError } from "@/lib/api-client";
import { ERROR_CODES } from "@/lib/constants";

const FIELD_LABELS_FA: Record<string, string> = {
  "customer.phone": "شماره موبایل",
  "customer.full_name": "نام و نام خانوادگی",
  "shipping.postal_code": "کد پستی",
  "shipping.address_line": "نشانی",
  "shipping.province": "استان",
  "shipping.city": "شهر",
  "shipping_method_code": "روش ارسال",
  acquisition: "منبع ورود",
};

/** Map API validation errors to a safe, actionable Persian message. */
export function checkoutSubmitErrorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) {
    return "ثبت با خطا مواجه شد. لطفاً دوباره تلاش کنید.";
  }
  if (err.errorCode === ERROR_CODES.VALIDATION_FAILED) {
    const first = err.details?.[0];
    const field = typeof first?.field === "string" ? first.field : undefined;
    if (field) {
      const label = FIELD_LABELS_FA[field] ?? field;
      return `اطلاعات واردشده نامعتبر است (${label}). لطفاً اصلاح کنید و دوباره تلاش کنید.`;
    }
    return "اطلاعات سفارش نامعتبر است. لطفاً فیلدهای تماس و ارسال را بررسی کنید.";
  }
  if (err.message) return err.message;
  return "ثبت با خطا مواجه شد. لطفاً دوباره تلاش کنید.";
}
