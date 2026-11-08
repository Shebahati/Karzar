"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { AbandonedCartSummary } from "@/services/abandoned-carts";
import { formatToman, toPersianDigits } from "@/lib/utils";
import { ChevronDown } from "react-iconly";

export function formatActivity(iso: string) {
  return new Date(iso).toLocaleString("fa-IR", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function durationSince(iso: string) {
  const ms = Date.now() - new Date(iso).getTime();
  const hours = Math.floor(ms / (1000 * 60 * 60));
  if (hours < 24) return `${toPersianDigits(hours)} ساعت پیش`;
  const days = Math.floor(hours / 24);
  return `${toPersianDigits(days)} روز پیش`;
}

export function formatProductCodes(item: AbandonedCartSummary["items"][number]) {
  const parts: string[] = [];
  if (item.product_sku) parts.push(`SKU: ${item.product_sku}`);
  if (item.manufacturer_code) parts.push(`کد سازنده: ${item.manufacturer_code}`);
  return parts.length ? parts.join(" — ") : "—";
}

export function CartProducts({ cart }: { cart: AbandonedCartSummary }) {
  return (
    <div className="mt-4 space-y-3 border-t border-border pt-4" data-testid="cart-products-panel">
      <p className="text-xs text-muted-foreground">
        برآورد ارزش بر اساس قیمت فعلی کاتالوگ — نه مبلغ تاریخی تسویه‌حساب.
      </p>
      {!cart.cart_value_is_complete ? (
        <p className="text-xs font-medium text-amber-700" data-testid="cart-value-incomplete">
          جمع سبد ناقص است — برخی اقلام قیمت‌گذاری نشده یا غیرقابل خریدند.
        </p>
      ) : null}
      <ul className="space-y-3">
        {cart.items.map((item) => (
          <li
            key={`${cart.cart_id}-${item.product_id}`}
            className="flex flex-wrap items-start gap-3 rounded-lg border border-border/60 bg-muted/30 p-3"
            data-testid="cart-product-row"
          >
            {item.thumbnail_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={item.thumbnail_url}
                alt=""
                className="h-14 w-14 shrink-0 rounded-md object-cover"
                loading="lazy"
              />
            ) : (
              <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-md bg-muted text-xs text-muted-foreground">
                بدون تصویر
              </div>
            )}
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                {item.is_missing_product ? (
                  <span className="font-medium text-foreground">
                    {item.product_name ?? `محصول #${item.product_id}`}
                  </span>
                ) : (
                  <Link
                    href={`/catalog/products/${item.product_id}/edit`}
                    className="font-medium text-foreground hover:text-primary"
                  >
                    {item.product_name ?? "محصول نامشخص"}
                  </Link>
                )}
                {item.is_missing_product ? (
                  <span className="rounded bg-destructive/10 px-2 py-0.5 text-xs text-destructive">
                    حذف‌شده / ناموجود
                  </span>
                ) : null}
                {!item.is_available && !item.is_missing_product ? (
                  <span className="rounded bg-amber-500/10 px-2 py-0.5 text-xs text-amber-700">
                    غیرقابل خرید یا بدون قیمت
                  </span>
                ) : null}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                {formatProductCodes(item)} — تعداد: {toPersianDigits(item.quantity)}
              </p>
              <p className="text-xs text-muted-foreground">
                قیمت واحد (برآورد):{" "}
                {item.unit_price_estimate ? formatToman(Number(item.unit_price_estimate)) : "—"} —
                جمع خط:{" "}
                {item.line_total_estimate ? formatToman(Number(item.line_total_estimate)) : "—"}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

type CartCardProps = {
  cart: AbandonedCartSummary;
  expanded: boolean;
  onToggle: () => void;
};

export function AbandonedCartCard({ cart, expanded, onToggle }: CartCardProps) {
  return (
    <li className="p-5" data-cart-id={cart.cart_id}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <p className="font-bold text-foreground">
            {cart.is_guest ? "مهمان ناشناس" : cart.customer_name}
          </p>
          {!cart.is_guest && cart.customer_phone ? (
            <p className="text-sm text-muted-foreground" dir="ltr">
              {cart.customer_phone}
            </p>
          ) : null}
          <p className="text-xs text-muted-foreground">
            {toPersianDigits(cart.product_line_count)} محصول — {toPersianDigits(cart.item_count)}{" "}
            قلم — آخرین فعالیت {formatActivity(cart.last_activity_at)} (
            {durationSince(cart.last_activity_at)})
          </p>
        </div>
        <div className="text-end">
          <p className="text-sm font-bold text-primary">{formatToman(Number(cart.cart_value))}</p>
          {cart.cart_value_is_estimate ? (
            <p className="text-[10px] text-muted-foreground">برآورد قیمت فعلی</p>
          ) : null}
          {!cart.cart_value_is_complete ? (
            <p className="text-[10px] text-amber-700">جمع ناقص</p>
          ) : null}
          {cart.user_id ? (
            <Link
              href={`/customers/${cart.user_id}`}
              className="text-xs text-muted-foreground hover:text-primary"
            >
              مشاهده مشتری
            </Link>
          ) : null}
        </div>
      </div>
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="mt-3 gap-1"
        onClick={onToggle}
        aria-expanded={expanded}
        data-testid="toggle-cart-products"
      >
        <ChevronDown size="small" set="light" />
        {expanded ? "بستن محصولات سبد" : "مشاهده محصولات سبد"}
      </Button>
      {expanded ? <CartProducts cart={cart} /> : null}
    </li>
  );
}
