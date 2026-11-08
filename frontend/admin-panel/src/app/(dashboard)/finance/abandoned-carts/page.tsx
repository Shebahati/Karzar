"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Bag2, ChevronDown } from "react-iconly";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useAbandonedCarts } from "@/features/abandoned-carts/queries";
import type { AbandonedCartSummary } from "@/services/abandoned-carts";
import { formatToman, toPersianDigits } from "@/lib/utils";

const INACTIVITY_OPTIONS = [
  { hours: 24, label: "۲۴ ساعت" },
  { hours: 48, label: "۴۸ ساعت" },
  { hours: 72, label: "۷۲ ساعت" },
  { hours: 168, label: "۷ روز" },
] as const;

const PAGE_SIZE = 20;

function formatActivity(iso: string) {
  return new Date(iso).toLocaleString("fa-IR", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function durationSince(iso: string) {
  const ms = Date.now() - new Date(iso).getTime();
  const hours = Math.floor(ms / (1000 * 60 * 60));
  if (hours < 24) return `${toPersianDigits(hours)} ساعت پیش`;
  const days = Math.floor(hours / 24);
  return `${toPersianDigits(days)} روز پیش`;
}

function CartProducts({ cart }: { cart: AbandonedCartSummary }) {
  return (
    <div className="mt-4 space-y-3 border-t border-border pt-4">
      <p className="text-xs text-muted-foreground">
        برآورد ارزش بر اساس قیمت فعلی کاتالوگ — نه مبلغ تاریخی تسویه‌حساب.
      </p>
      <ul className="space-y-3">
        {cart.items.map((item) => (
          <li
            key={`${cart.cart_id}-${item.product_id}`}
            className="flex flex-wrap items-start gap-3 rounded-lg border border-border/60 bg-muted/30 p-3"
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
                <Link
                  href={`/catalog/products/${item.product_id}/edit`}
                  className="font-medium text-foreground hover:text-primary"
                >
                  {item.product_name ?? "محصول نامشخص"}
                </Link>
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
                کد: {item.manufacturer_code ?? item.product_sku ?? "—"} — تعداد:{" "}
                {toPersianDigits(item.quantity)}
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

export default function AbandonedCartsPage() {
  const [inactiveHours, setInactiveHours] = useState(24);
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  const { data, isPending, isError, error } = useAbandonedCarts({
    page,
    page_size: PAGE_SIZE,
    inactive_hours: inactiveHours,
  });

  const carts = data?.data ?? [];
  const total = data?.meta.total_count ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const registeredCount = useMemo(
    () => carts.filter((c) => !c.is_guest).length,
    [carts],
  );
  const guestCount = useMemo(() => carts.filter((c) => c.is_guest).length, [carts]);

  return (
    <div className="admin-page mx-auto flex max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="admin-page-title">سبدهای رهاشده</h2>
          <p className="admin-page-subtitle">
            سبدهای خرید غیرخالی با فعالیت قدیمی‌تر از آستانهٔ انتخاب‌شده
            {data ? ` — ${toPersianDigits(total)} مورد در کل` : ""}
          </p>
        </div>
        <Select
          value={String(inactiveHours)}
          onValueChange={(v) => {
            setInactiveHours(Number(v));
            setPage(1);
          }}
        >
          <SelectTrigger className="w-[180px]" aria-label="دورهٔ عدم فعالیت">
            <SelectValue placeholder="دوره" />
          </SelectTrigger>
          <SelectContent>
            {INACTIVITY_OPTIONS.map((opt) => (
              <SelectItem key={opt.hours} value={String(opt.hours)}>
                بیش از {opt.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {data ? (
        <p className="text-sm text-muted-foreground">
          در این صفحه: {toPersianDigits(registeredCount)} ثبت‌نام‌شده، {toPersianDigits(guestCount)}{" "}
          مهمان ناشناس (بدون توکن مهمان)
        </p>
      ) : null}

      <Card className="admin-card">
        <CardContent className="p-0">
          {isPending ? (
            <div className="flex flex-col gap-3 p-6">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : isError ? (
            <p className="p-6 text-sm text-destructive">{(error as Error).message}</p>
          ) : carts.length === 0 ? (
            <p className="p-8 text-center text-sm text-muted-foreground">سبد رهاشده‌ای یافت نشد.</p>
          ) : (
            <ul className="divide-y divide-border">
              {carts.map((cart) => {
                const open = expanded[cart.cart_id] ?? false;
                return (
                  <li key={cart.cart_id} className="p-5">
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
                          {toPersianDigits(cart.product_line_count)} محصول —{" "}
                          {toPersianDigits(cart.item_count)} قلم — آخرین فعالیت{" "}
                          {formatActivity(cart.last_activity_at)} ({durationSince(cart.last_activity_at)})
                        </p>
                      </div>
                      <div className="text-end">
                        <p className="text-sm font-bold text-primary">
                          {formatToman(Number(cart.cart_value))}
                        </p>
                        {cart.cart_value_is_estimate ? (
                          <p className="text-[10px] text-muted-foreground">برآورد قیمت فعلی</p>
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
                      onClick={() =>
                        setExpanded((prev) => ({ ...prev, [cart.cart_id]: !open }))
                      }
                      aria-expanded={open}
                    >
                      <ChevronDown size="small" set="light" />
                      {open ? "بستن محصولات سبد" : "مشاهده محصولات سبد"}
                    </Button>
                    {open ? <CartProducts cart={cart} /> : null}
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      {totalPages > 1 ? (
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            قبلی
          </Button>
          <span className="text-sm text-muted-foreground">
            صفحه {toPersianDigits(page)} از {toPersianDigits(totalPages)}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            بعدی
          </Button>
        </div>
      ) : null}

      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <Bag2 size="small" set="light" />
        مرتب‌سازی: جدیدترین فعالیت در بالا — مهمان‌ها بدون شماره تماس یا توکن
      </div>
    </div>
  );
}
