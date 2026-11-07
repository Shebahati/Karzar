import type { BrandBulkAdjustmentDirection, BrandBulkPricingPreviewLine } from "@/types/brand-bulk-pricing";

const FIXED_AMOUNT_NOTE =
  "تغییر با مبلغ ثابت در نسخه بعدی پشتیبانی می‌شود؛ فعلاً فقط درصد فعال است.";

export function fixedAmountDeferredNote(): string {
  return FIXED_AMOUNT_NOTE;
}

/** Align with backend `decimal_to_api_string` trimming for percent amounts. */
export function normalizePercentAmountString(raw: string): string {
  const trimmed = raw.trim().replace(/,/g, "");
  const match = trimmed.match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) return trimmed;
  const whole = match[1].replace(/^0+(?=\d)/, "") || "0";
  const frac = (match[2] ?? "").replace(/0+$/, "");
  if (!frac) return whole;
  return `${whole}.${frac}`;
}

export type AmountValidationResult = { ok: true; normalized: string } | { ok: false; message: string };

export function validatePercentAmount(
  raw: string,
  direction: BrandBulkAdjustmentDirection,
): AmountValidationResult {
  const trimmed = raw.trim().replace(/,/g, "");
  if (!trimmed) {
    return { ok: false, message: "درصد تغییر را وارد کنید." };
  }
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) {
    return { ok: false, message: "درصد باید عدد مثبت با حداکثر دو رقم اعشار باشد." };
  }
  const normalized = normalizePercentAmountString(trimmed);
  const whole = BigInt(normalized.includes(".") ? normalized.split(".")[0] : normalized);
  const fracPart = normalized.includes(".") ? normalized.split(".")[1] : "";
  const hundredths = whole * BigInt(100) + BigInt((fracPart + "00").slice(0, 2) || "0");
  if (hundredths <= BigInt(0)) {
    return { ok: false, message: "درصد باید بزرگ‌تر از صفر باشد." };
  }
  if (hundredths > BigInt(10000)) {
    return { ok: false, message: "افزایش درصدی نمی‌تواند بیش از ۱۰۰٪ باشد." };
  }
  if (direction === "decrease" && hundredths >= BigInt(10000)) {
    return { ok: false, message: "کاهش درصدی باید کمتر از ۱۰۰٪ باشد." };
  }
  return { ok: true, normalized };
}

export function isInteractionGenerationCurrent(
  capturedGeneration: number,
  currentGeneration: number,
): boolean {
  return capturedGeneration === currentGeneration;
}

export const conflictReasonFa: Record<string, string> = {
  missing_base_price: "قیمت پایه تعریف نشده است",
  non_positive_result: "قیمت جدید صفر یا منفی می‌شود",
  new_base_price_invalidates_discount: "قیمت جدید با تخفیف (original_price) تعارض دارد",
};

export const lineStatusFa: Record<string, string> = {
  pending: "آماده اعمال",
  conflict: "تعارض",
  skipped: "رد شده",
  applied: "اعمال‌شده",
};

export type PreviewFilter = "all" | "pending" | "conflict" | "skipped";

export function filterPreviewLines(
  lines: BrandBulkPricingPreviewLine[],
  filter: PreviewFilter,
): BrandBulkPricingPreviewLine[] {
  if (filter === "all") return lines;
  return lines.filter((line) => line.line_status === filter);
}

function moneyToCents(value: string): bigint {
  const normalized = value.trim();
  const negative = normalized.startsWith("-");
  const unsigned = negative ? normalized.slice(1) : normalized;
  const [whole, frac = ""] = unsigned.split(".");
  const safeWhole = whole === "" ? "0" : whole;
  const fracPart = (frac + "00").slice(0, 2);
  const cents = BigInt(safeWhole) * BigInt(100) + BigInt(fracPart || "0");
  return negative ? -cents : cents;
}

function centsToMoney(cents: bigint): string {
  const zero = BigInt(0);
  const negative = cents < zero;
  const abs = negative ? -cents : cents;
  const whole = abs / BigInt(100);
  const frac = (abs % BigInt(100)).toString().padStart(2, "0");
  const body = `${whole}.${frac}`;
  return negative ? `-${body}` : body;
}

export function sumMoneyStrings(values: (string | null | undefined)[]): string {
  let total = BigInt(0);
  for (const value of values) {
    if (!value) continue;
    total += moneyToCents(value);
  }
  return centsToMoney(total);
}

export function moneyDiff(newValue: string, oldValue: string): string {
  return centsToMoney(moneyToCents(newValue) - moneyToCents(oldValue));
}

export function previewMatchesForm(
  preview: {
    brand_id: number;
    direction: BrandBulkAdjustmentDirection;
    amount: string;
  },
  brandId: string,
  direction: BrandBulkAdjustmentDirection,
  amountNormalized: string,
): boolean {
  return (
    preview.brand_id === Number(brandId) &&
    preview.direction === direction &&
    normalizePercentAmountString(preview.amount) === normalizePercentAmountString(amountNormalized)
  );
}

/** Neutralize spreadsheet formula injection while preserving cell content. */
export function csvEscapeCell(value: string | number): string {
  const text = String(value);
  const needsFormulaGuard = /^[=+\-@\t\r]/.test(text);
  const inner = text.replace(/"/g, '""');
  const guarded = needsFormulaGuard ? `'${inner}` : inner;
  return `"${guarded}"`;
}

export function buildPreviewCsv(
  lines: BrandBulkPricingPreviewLine[],
  meta: { brandName: string; direction: string; amount: string },
): string {
  const header = [
    "product_id",
    "sku",
    "product_name",
    "old_base_price",
    "new_base_price",
    "line_status",
    "conflict_reason",
  ];
  const rows = lines.map((line) =>
    [
      line.product_id,
      line.sku,
      line.product_name ?? "",
      line.old_base_price ?? "",
      line.new_base_price ?? "",
      line.line_status,
      line.conflict_reason ?? "",
    ]
      .map((cell) => csvEscapeCell(cell))
      .join(","),
  );
  const metaRow = `# brand=${meta.brandName}; direction=${meta.direction}; percent=${meta.amount}`;
  return [metaRow, header.join(","), ...rows].join("\n");
}

export function downloadTextFile(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
