"use client";

import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { catalogService } from "@/services/catalog";

function formattedCount(value: number): string {
  return value.toLocaleString("fa-IR");
}

/** The public-products intersection, queried from the same product API as the shop.
 * Admin is authenticated, so is_active must be set explicitly to mirror public reads.
 */
export function HomeDiscountEligibility() {
  const preview = useQuery({
    queryKey: ["home-layout", "sale-eligibility"],
    queryFn: () =>
      catalogService.listProducts({
        limit: 1,
        skip: 0,
        on_sale: true,
        in_stock: true,
        is_active: true,
        sort: "discount_desc",
      }),
    retry: false,
    staleTime: 0,
  });

  const count = preview.data?.meta.total_count;
  return (
    <div className="rounded-xl border border-border/60 bg-card px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">وضعیت واقعی کروسل پرتخفیف‌ها</span>
        <Button type="button" size="sm" variant="outline" onClick={() => void preview.refetch()} disabled={preview.isFetching}>
          بازبینی محصولات
        </Button>
      </div>
      {preview.isPending ? (
        <p className="mt-2 text-muted-foreground">در حال بررسی محصولات قابل نمایش…</p>
      ) : preview.isError ? (
        <p role="alert" className="mt-2 text-destructive">
          دریافت وضعیت تخفیف‌ها ناموفق بود؛ این خطا به معنی نبود محصول تخفیف‌دار نیست.
        </p>
      ) : (
        <>
          <p className="mt-2">
            تعداد محصولات فعال، موجود و دارای تخفیف معتبر:{" "}
            <strong>{formattedCount(count ?? 0)}</strong>
          </p>
          {count === 0 ? (
            <p className="mt-2 text-amber-700">
              کروسل فروشگاه با این شرایط خالی می‌ماند. در محصول باید قیمت فعلی مثبت و
              «قیمت قبل از تخفیف» بزرگ‌تر از قیمت فعلی باشد؛ همچنین محصول فعال و موجود باشد.
            </p>
          ) : null}
        </>
      )}
    </div>
  );
}

export function HomeCategoryEligibility({ categoryId }: { categoryId: number }) {
  const preview = useQuery({
    queryKey: ["home-layout", "category-eligibility", categoryId],
    queryFn: () =>
      catalogService.listProducts({
        limit: 1,
        skip: 0,
        category_id: categoryId,
        in_stock: true,
        is_active: true,
      }),
    enabled: Number.isInteger(categoryId) && categoryId > 0,
    retry: false,
    staleTime: 0,
  });

  if (!(Number.isInteger(categoryId) && categoryId > 0)) {
    return (
      <p className="text-sm text-amber-700">
        برای پیش‌نمایش دقیق و جلوگیری از انتخاب اشتباه، ابتدا دستهٔ مشخصی را انتخاب کنید.
      </p>
    );
  }

  if (preview.isPending) {
    return <p className="text-sm text-muted-foreground">در حال شمارش محصولات قابل نمایش…</p>;
  }
  if (preview.isError) {
    return (
      <p role="alert" className="text-sm text-destructive">
        بررسی موجودی این دسته ناموفق بود؛ نمی‌توان دربارهٔ خالی‌بودن کروسل نتیجه گرفت.
      </p>
    );
  }

  const count = preview.data?.meta.total_count ?? 0;
  return (
    <div className="rounded-lg border border-border/60 px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>محصولات فعال و موجود در زیر‌درخت دستهٔ انتخابی: <strong>{formattedCount(count)}</strong></span>
        <Button type="button" size="sm" variant="outline" onClick={() => void preview.refetch()} disabled={preview.isFetching}>
          بازبینی
        </Button>
      </div>
      {count === 0 ? (
        <p className="mt-2 text-amber-700">
          این کروسل روی فروشگاه خالی می‌شود. شناسهٔ دسته، زیرمجموعه‌ها و وضعیت
          فعال/موجود محصولات را بررسی کنید؛ انتخاب این دسته فقط با عنوان کروسل تغییر نمی‌کند.
        </p>
      ) : null}
    </div>
  );
}
