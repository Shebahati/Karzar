"use client";

import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { catalogService } from "@/services/catalog";
import { useFlatCategories } from "@/features/catalog/queries";
import { countProductsWithDeclaredImages } from "./home-image-eligibility";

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
        limit: 12,
        skip: 0,
        on_sale: true,
        in_stock: true,
        is_active: true,
        sort: "discount_desc",
      }),
    retry: false,
    staleTime: 0,
  });

  const count = preview.data?.meta.total_count ?? -1;
  const countIsValid = Number.isSafeInteger(count) && count >= 0;
  const sampled = preview.data?.data ?? [];
  const candidateImages = countProductsWithDeclaredImages(sampled);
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
      ) : !countIsValid ? (
        <p role="alert" className="mt-2 text-destructive">
          شمارندهٔ API تخفیف‌ها نامعتبر است؛ نمی‌توان تعداد محصولات را صفر در نظر گرفت.
        </p>
      ) : (
        <>
          <p className="mt-2">
            تعداد محصولات فعال، موجود و دارای تخفیف معتبر:{" "}
            <strong>{formattedCount(count ?? 0)}</strong>
          </p>
          <p className="mt-1">
            در {formattedCount(sampled.length)} محصول اول، دارای حداقل یک نشانی عکس غیرپیش‌فرض:{" "}
            <strong>{formattedCount(candidateImages)}</strong>
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            وجود نشانی تصویر به‌تنهایی کافی نیست. فروشگاه آدرس‌ها را با
            hasPublicProductImage و فهرست میزبان‌های مجاز Next.js هم کنترل می‌کند؛
            عدد بالا تضمین نمایش کارت نیست.
          </p>
          {count !== undefined && count > 0 && candidateImages === 0 ? (
            <p className="mt-2 text-amber-700">
              محصولات تخفیف‌دار وجود دارند ولی هیچ تصویر نامزد در نمونه دیده نشد.
              کروسل فروشگاه می‌تواند به همین علت کاملاً ناپدید شود.
            </p>
          ) : null}
          {sampled.length > 0 ? (
            <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
              {sampled.map((product) => (
                <li key={product.id}>
                  <span dir="ltr">{product.sku}</span>
                  {" — "}
                  {countProductsWithDeclaredImages([product]) ? "دارای نشانی تصویر" : "بدون نشانی تصویر معتبر در DTO"}
                </li>
              ))}
            </ul>
          ) : null>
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

export function HomeCategoryEligibility({
  categoryId,
  displayLimit = 12,
}: {
  categoryId: number;
  displayLimit?: number;
}) {
  const safeDisplay = Number.isFinite(displayLimit)
    ? Math.max(1, Math.min(48, Math.floor(displayLimit)))
    : 12;
  // Keep the Admin image diagnosis aligned with the Storefront's bounded pool.
  const poolLimit = Math.min(96, Math.max(48, safeDisplay * 4));
  const { data: categories = [], isError: categoryTreeError } = useFlatCategories();
  const selected = categories.find((item) => item.id === categoryId);
  const preview = useQuery({
    queryKey: ["home-layout", "category-eligibility", categoryId, poolLimit],
    queryFn: () =>
      catalogService.listProducts({
        limit: poolLimit,
        skip: 0,
        category_id: categoryId,
        in_stock: true,
        is_active: true,
        // Match the public HomeCategoryCarousel's first 12 products.
        sort: "newest",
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

  const count = preview.data?.meta.total_count ?? -1;
  if (!Number.isSafeInteger(count) || count < 0) {
    return (
      <p role="alert" className="text-sm text-destructive">
        شمارندهٔ محصولات این دسته نامعتبر است؛ صفر بودن موجودی تأیید نشده است.
      </p>
    );
  }
  const sampled = preview.data?.data ?? [];
  const candidateImages = countProductsWithDeclaredImages(sampled);
  return (
    <div className="rounded-lg border border-border/60 px-3 py-2 text-sm">
      <p className="mb-2 text-muted-foreground">
        دستهٔ واقعی متصل به این کروسل:{" "}
        <strong>{selected?.name ?? (categoryTreeError ? "بازیابی نام دسته ناموفق بود" : "شناسه در فهرست فعلی پیدا نشد")}</strong>
        {" "}— شناسهٔ {formattedCount(categoryId)}
      </p>
      <p className="mb-2 text-xs text-muted-foreground">
        عنوان تبلیغاتی کروسل، دستهٔ محصولات را تعیین نمی‌کند. برای نمایش همهٔ
        دستگاه‌های صنعتی باید ریشهٔ مربوط به آن گروه انتخاب شود، نه صرفاً یک زیردسته.
      </p>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>محصولات فعال و موجود در زیر‌درخت دستهٔ انتخابی: <strong>{formattedCount(count)}</strong></span>
        <Button type="button" size="sm" variant="outline" onClick={() => void preview.refetch()} disabled={preview.isFetching}>
          بازبینی
        </Button>
      </div>
      {sampled.length > 0 ? (
        <p className="mt-2 text-xs text-muted-foreground">
          در {formattedCount(sampled.length)} محصول از مجموعهٔ نمونهٔ کروسل، دارای نشانی تصویر غیرپیش‌فرض:{" "}
          {formattedCount(candidateImages)}. این شمارش تضمین نمایش تصویر نیست.
        </p>
      ) : null}
      {count > 0 && candidateImages === 0 ? (
        <p className="mt-2 text-amber-700">
          محصولات این دسته موجودند، ولی در نمونه نشانی تصویری دیده نشد؛
          کروسل ممکن است به دلیل حذف محصولات بدون عکس خالی باشد.
        </p>
      ) : null}
      {count === 0 ? (
        <p className="mt-2 text-amber-700">
          این کروسل روی فروشگاه خالی می‌شود. شناسهٔ دسته، زیرمجموعه‌ها و وضعیت
          فعال/موجود محصولات را بررسی کنید؛ انتخاب این دسته فقط با عنوان کروسل تغییر نمی‌کند.
        </p>
      ) : null}
    </div>
  );
}
