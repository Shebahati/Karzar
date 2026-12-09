"use client";

import { SafeImage } from "@/components/ui/safe-image";
import { FAMILY_IMAGE_CAPTION, productImageAlt } from "@/lib/product-image";
import { ProductNameText } from "@/components/product/product-name-text";
import { formatToman, toPersianDigits } from "@/lib/utils";
import type { CartLine } from "@/store/cart-store";

export function OrderSummary({
  lines,
  isInquiry,
  shippingToman = null,
  shippingDisplay = "prepaid",
}: {
  lines: CartLine[];
  isInquiry: boolean;
  shippingToman?: number | null;
  /** prepaid | receiver_due | none — never infer free shipping from amount 0 */
  shippingDisplay?: "prepaid" | "receiver_due" | "none";
}) {
  const itemsTotal = lines.reduce(
    (sum, l) => sum + Number(l.product.base_price ?? 0) * l.quantity,
    0,
  );
  const shippingExcluded = shippingDisplay === "receiver_due" || shippingDisplay === "none";
  const payable = itemsTotal + (isInquiry || shippingExcluded ? 0 : (shippingToman ?? 0));

  return (
    <div className="rounded-2xl bg-card p-6 shadow-card">
      <h2 className="text-base font-bold text-foreground">
        {isInquiry ? "اقلام استعلام" : "خلاصه سفارش"}
      </h2>

      <ul className="mt-4 space-y-3">
        {lines.map((line) => (
          <li key={line.product.id} className="flex items-center gap-3">
            <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-accent">
              <SafeImage
                src={line.product.thumbnail ?? ""}
                alt={productImageAlt(line.product.name, line.product.thumbnail_image_role)}
                fill
                sizes="56px"
                className="object-contain p-1"
                fallback={
                  <span className="grid h-full w-full place-items-center text-sm font-medium text-[#5E5F5E]">
                    {(line.product.name || "ک").slice(0, 1)}
                  </span>
                }
              />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-2">
                <p className="line-clamp-2 text-sm font-bold leading-snug text-foreground">
                  <ProductNameText name={line.product.name} code={line.product.sku} />
                </p>
                <span
                  className="inline-flex shrink-0 items-center gap-0.5 rounded-md bg-[#D02327]/10 px-1.5 py-0.5 text-[11px] font-bold text-[#D02327] tnum"
                  aria-label={`تعداد ${toPersianDigits(line.quantity)}`}
                >
                  <span aria-hidden>×</span>
                  {toPersianDigits(line.quantity)}
                </span>
              </div>
              {line.product.thumbnail_image_role === "family_representative" && (
                <p data-testid="secondary-family-caption" className="mt-1 text-[11px] leading-5 text-steel">
                  {FAMILY_IMAGE_CAPTION}
                </p>
              )}
              <p className="mt-1 text-xs text-[#5E5F5E] tnum">
                {line.product.base_price
                  ? formatToman(Number(line.product.base_price) * line.quantity)
                  : "استعلام قیمت"}
              </p>
            </div>
          </li>
        ))}
      </ul>

      {!isInquiry && (
        <div className="mt-5 space-y-2 border-t border-border/60 pt-4 text-sm">
          <div className="flex items-center justify-between text-[#5E5F5E]">
            <span>محصولات</span>
            <span className="tnum">{formatToman(itemsTotal)}</span>
          </div>
          <div className="flex items-center justify-between text-[#5E5F5E]">
            <span>هزینه ارسال</span>
            <span className="text-end">
              {shippingDisplay === "receiver_due"
                ? "پرداخت هنگام تحویل"
                : shippingToman == null
                  ? "پس از انتخاب سرویس"
                  : formatToman(shippingToman)}
            </span>
          </div>
          {shippingDisplay === "receiver_due" && (
            <p className="text-xs leading-5 text-steel">ارسال: پس‌کرایه (در مبلغ آنلاین لحاظ نمی‌شود)</p>
          )}
          <div className="flex items-center justify-between font-bold text-foreground">
            <span>مبلغ قابل پرداخت آنلاین</span>
            <span className="tnum">{formatToman(payable)}</span>
          </div>
          <p className="text-xs leading-5 text-steel">
            قیمت کالا، قیمت نهایی فروش است (مالیات جداگانه اضافه نمی‌شود).
          </p>
        </div>
      )}
    </div>
  );
}
