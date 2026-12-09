"use client";

import { useMemo, useState } from "react";
import { Bag2 } from "react-iconly";

import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { AbandonedCartCard } from "@/features/abandoned-carts/abandoned-cart-cards";
import { useAbandonedCarts } from "@/features/abandoned-carts/queries";
import { toPersianDigits } from "@/lib/utils";

const DEFAULT_INACTIVE_HOURS = 1;

const INACTIVITY_OPTIONS = [
  { hours: DEFAULT_INACTIVE_HOURS, label: "۱ ساعت" },
  { hours: 3, label: "۳ ساعت" },
  { hours: 6, label: "۶ ساعت" },
  { hours: 12, label: "۱۲ ساعت" },
  { hours: 24, label: "۲۴ ساعت" },
  { hours: 48, label: "۴۸ ساعت" },
  { hours: 72, label: "۷۲ ساعت" },
  { hours: 168, label: "۷ روز" },
] as const;

const PAGE_SIZE = 20;

export default function AbandonedCartsPage() {
  const [inactiveHours, setInactiveHours] = useState(DEFAULT_INACTIVE_HOURS);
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
            سبدهای خرید غیرخالی با حداقل مدت عدم فعالیت انتخاب‌شده؛ شامل همهٔ سبدهای قدیمی‌تر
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
                حداقل {opt.label}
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
            <ul className="divide-y divide-border" data-testid="abandoned-cart-list">
              {carts.map((cart) => (
                <AbandonedCartCard
                  key={cart.cart_id}
                  cart={cart}
                  expanded={expanded[cart.cart_id] ?? false}
                  onToggle={() =>
                    setExpanded((prev) => ({
                      ...prev,
                      [cart.cart_id]: !prev[cart.cart_id],
                    }))
                  }
                />
              ))}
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
