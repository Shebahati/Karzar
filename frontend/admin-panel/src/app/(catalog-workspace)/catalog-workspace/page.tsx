"use client";

import { useQuery } from "@tanstack/react-query";

import { env } from "@/config/env";
import { catalogWorkspaceService, type CatalogStatistics } from "@/services/catalog-workspace";

const metrics: { key: keyof CatalogStatistics; label: string }[] = [
  { key: "total_products", label: "کل محصولات حذف‌نشده" },
  { key: "active_products", label: "محصولات فعال" },
  { key: "inactive_products", label: "محصولات غیرفعال" },
  { key: "products_with_image", label: "محصولات دارای تصویر غیرجایگزین" },
  { key: "products_without_image", label: "محصولات بدون تصویر غیرجایگزین" },
  { key: "products_without_description", label: "محصولات بدون توضیحات" },
  { key: "categories_with_products", label: "دسته‌بندی‌های دارای محصول" },
  { key: "brands_with_products", label: "برندهای دارای محصول" },
];

export default function CatalogWorkspaceDashboard() {
  const query = useQuery({
    queryKey: ["catalog-workspace", "statistics"],
    queryFn: catalogWorkspaceService.statistics,
    enabled: !env.USE_MOCK,
    retry: false,
  });

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">داشبورد کاتالوگ</h1>
        {!env.USE_MOCK && (
          <button type="button" onClick={() => void query.refetch()} disabled={query.isFetching}
            className="rounded-lg border px-4 py-2 text-sm font-medium disabled:opacity-50">
            به‌روزرسانی
          </button>
        )}
      </div>
      {env.USE_MOCK ? (
        <p role="status" className="rounded-xl border bg-card p-5">آمار کاتالوگ در حالت آزمایشی در دسترس نیست.</p>
      ) : query.isError ? (
        <p role="alert" className="rounded-xl border bg-card p-5">دریافت آمار کاتالوگ ناموفق بود. دوباره تلاش کنید.</p>
      ) : query.isPending ? (
        <p role="status" className="rounded-xl border bg-card p-5">در حال دریافت آمار کاتالوگ…</p>
      ) : (
        <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {metrics.map(({ key, label }) => (
            <div key={key} className="rounded-xl border bg-card p-5">
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="mt-3 text-3xl font-bold tabular-nums">{query.data[key].toLocaleString("fa-IR")}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
