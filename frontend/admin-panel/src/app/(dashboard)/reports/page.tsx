"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Activity, Bag2, Buy, Chart, Danger, Wallet } from "react-iconly";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { StatValue } from "@/components/ui/stat-value";
import { useWebsitePaidSales } from "@/features/hesabfa/queries";
import { useAcquisitionReport, useOrders } from "@/features/orders/queries";
import { useProductStatistics, useProducts } from "@/features/catalog/queries";
import { formatNumber, formatToman } from "@/lib/utils";
import type { IconlyIcon } from "@/components/layout/nav.config";

interface ReportStatProps {
  label: string;
  value: string;
  icon: IconlyIcon;
  loading?: boolean;
  hint?: string;
}

function ReportStat({ label, value, icon: Icon, loading, hint }: ReportStatProps) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3 p-5 sm:gap-4">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-accent">
          <Icon set="bulk" size={24} primaryColor="#D02327" />
        </div>
        <div className="min-w-0 flex-1 overflow-visible">
          <p className="text-sm leading-snug text-muted-foreground">{label}</p>
          {loading ? (
            <Skeleton className="mt-1 h-6 w-24" />
          ) : (
            <StatValue value={value} className="mt-0.5" />
          )}
          {hint ? <p className="mt-0.5 text-[11px] text-muted-foreground">{hint}</p> : null}
        </div>
      </CardContent>
    </Card>
  );
}

export default function ReportsPage() {
  const [acquisitionFrom, setAcquisitionFrom] = useState("");
  const [acquisitionTo, setAcquisitionTo] = useState("");
  const acquisitionParams = useMemo(() => {
    const params: { from_date?: string; to_date?: string } = {};
    if (acquisitionFrom) {
      params.from_date = `${acquisitionFrom}T00:00:00+03:30`;
    }
    if (acquisitionTo) {
      params.to_date = `${acquisitionTo}T23:59:59+03:30`;
    }
    return params;
  }, [acquisitionFrom, acquisitionTo]);
  const { data: acquisitionReport, isPending: acquisitionPending, isError: acquisitionError } =
    useAcquisitionReport(acquisitionParams);
  const { data: stats, isPending: statsPending, isError: statsError } = useProductStatistics();
  const { data: websiteSalesSummary, isPending: salesPending } = useWebsitePaidSales();
  const { data: ordersData, isPending: ordersPending } = useOrders({ limit: 200 });
  const { data: productsData, isPending: productsPending } = useProducts({
    limit: 50,
    // Prefer low/out samples for ops attention when listing product rows.
  });

  const orders = ordersData?.data ?? [];
  const products = productsData?.data ?? [];

  const purchases = orders.filter((o) => o.mode === "purchase");
  const inquiries = orders.filter((o) => o.mode === "inquiry");
  const websiteRevenue =
    websiteSalesSummary?.website_paid_total_toman != null
      ? Number(websiteSalesSummary.website_paid_total_toman)
      : null;
  const websitePaidCount = websiteSalesSummary?.website_paid_order_count ?? null;
  const outOfStock = products.filter((p) => p.stock_status === "out_of_stock");

  const needsAction = orders.filter(
    (o) =>
      o.status === "inquiry_review" ||
      o.status === "paid" ||
      o.status === "processing" ||
      o.status === "shipped",
  );

  const ordersLoading = ordersPending;
  const catalogLoading = statsPending;

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div>
        <h2 className="admin-page-title">گزارش‌ها</h2>
        <p className="admin-page-subtitle">
          آمار کاتالوگ از سرور؛ فروش وبسایت فقط از تراکنش‌های تأییدشده غیر-mock
        </p>
      </div>

      <div
        role="status"
        className="rounded-xl border border-border/70 bg-card px-4 py-3 text-sm leading-7 text-muted-foreground shadow-sm"
      >
        بخش کاتالوگ از{" "}
        <span className="font-bold text-foreground">GET /products/statistics</span> تغذیه می‌شود.
        صف «نیازمند اقدام» هنوز از حداکثر ۲۰۰ سفارش اخیر محاسبه می‌شود تا وقتی{" "}
        <span className="font-bold text-foreground">/reports</span> اختصاصی در بک‌اند آماده شود.
      </div>

      <div>
        <h3 className="mb-3 text-sm font-bold text-foreground">کاتالوگ (آمار سرور)</h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <ReportStat
            label="کل محصولات"
            value={statsError ? "—" : formatNumber(stats?.total_products ?? 0)}
            icon={Bag2 as IconlyIcon}
            loading={catalogLoading}
            hint={stats ? `${formatNumber(stats.active_products)} فعال` : undefined}
          />
          <ReportStat
            label="محصولات موجود"
            value={
              statsError
                ? "—"
                : formatNumber(
                    stats?.available_products ?? Number(stats?.total_stock_quantity ?? 0),
                  )
            }
            icon={Chart as IconlyIcon}
            loading={catalogLoading}
          />
          <ReportStat
            label="دسته / برند"
            value={
              statsError
                ? "—"
                : `${formatNumber(stats?.categories ?? 0)} / ${formatNumber(stats?.brands ?? 0)}`
            }
            icon={Activity as IconlyIcon}
            loading={catalogLoading}
          />
          <ReportStat
            label="کالاهای ناموجود (نمونه)"
            value={formatNumber(outOfStock.length)}
            icon={Danger as IconlyIcon}
            loading={productsPending}
          />
        </div>
      </div>

      <div>
        <h3 className="mb-3 text-sm font-bold text-foreground">سفارش‌ها (نمونهٔ اخیر)</h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <ReportStat
            label="کل سفارش‌ها (نمونه)"
            value={formatNumber(orders.length)}
            icon={Buy as IconlyIcon}
            loading={ordersLoading}
          />
          <ReportStat
            label="سفارش خرید"
            value={formatNumber(purchases.length)}
            icon={Chart as IconlyIcon}
            loading={ordersLoading}
          />
          <ReportStat
            label="استعلام قیمت"
            value={formatNumber(inquiries.length)}
            icon={Activity as IconlyIcon}
            loading={ordersLoading}
          />
          <ReportStat
            label="فروش وبسایت (تأییدشده)"
            value={websiteRevenue != null ? formatToman(websiteRevenue) : "—"}
            icon={Wallet as IconlyIcon}
            loading={salesPending}
            hint={
              websitePaidCount != null
                ? `${formatNumber(websitePaidCount)} سفارش پرداخت‌شده`
                : undefined
            }
          />
        </div>
      </div>


      <div>
        <h3 className="mb-3 text-sm font-bold text-foreground">منابع ورود سفارش (سرور)</h3>
        <div className="mb-3 flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-muted-foreground" htmlFor="acq-from">از تاریخ</label>
            <Input
              id="acq-from"
              type="date"
              value={acquisitionFrom}
              onChange={(e) => setAcquisitionFrom(e.target.value)}
              className="w-[11rem]"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-muted-foreground" htmlFor="acq-to">تا تاریخ</label>
            <Input
              id="acq-to"
              type="date"
              value={acquisitionTo}
              onChange={(e) => setAcquisitionTo(e.target.value)}
              className="w-[11rem]"
            />
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              setAcquisitionFrom("");
              setAcquisitionTo("");
            }}
          >
            پاک کردن بازه
          </Button>
        </div>
        <Card>
          <CardContent className="p-0">
            {acquisitionPending ? (
              <Skeleton className="m-4 h-32 w-full" />
            ) : acquisitionError ? (
              <p className="p-4 text-sm text-destructive">بارگذاری گزارش منابع ورود ناموفق بود.</p>
            ) : !acquisitionReport?.rows.length ? (
              <p className="p-4 text-sm text-muted-foreground">داده‌ای برای نمایش وجود ندارد.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-sm">
                  <thead>
                    <tr className="border-b border-border text-muted-foreground">
                      <th className="px-4 py-3 text-start font-medium">منبع</th>
                      <th className="px-4 py-3 text-start font-medium">سفارش</th>
                      <th className="px-4 py-3 text-start font-medium">پرداخت‌شده</th>
                      <th className="px-4 py-3 text-start font-medium">فروش (تومان)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {acquisitionReport.rows.map((row) => (
                      <tr key={row.source} className="border-b border-border/60 last:border-0">
                        <td className="px-4 py-3 font-medium text-foreground">{row.source_label}</td>
                        <td className="px-4 py-3 tnum">{formatNumber(row.order_count)}</td>
                        <td className="px-4 py-3 tnum">{formatNumber(row.paid_order_count)}</td>
                        <td className="px-4 py-3 tnum">{formatToman(Number(row.paid_sales_toman))}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-base font-bold text-foreground">نیازمند اقدام ادمین</h3>
            <Badge variant="outline">{formatNumber(needsAction.length)} مورد</Badge>
          </div>
          {ordersLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : needsAction.length === 0 ? (
            <p className="text-sm text-muted-foreground">همه پرونده‌ها به‌روز هستند.</p>
          ) : (
            <ul className="divide-y divide-border">
              {needsAction.slice(0, 8).map((order) => (
                <li
                  key={order.id}
                  className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <p className="text-sm font-bold tnum">{order.tracking_code}</p>
                    <p className="text-xs text-muted-foreground">
                      {order.customer_name} — {order.status_label}
                    </p>
                  </div>
                  <Button asChild variant="outline" size="sm">
                    <Link href={`/orders/${order.id}`}>اقدام</Link>
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-warning/15">
              <Danger set="bulk" size={22} primaryColor="#B45309" />
            </div>
            <div>
              <h3 className="text-base font-bold text-foreground">کالاهای ناموجود (نمونه صفحه)</h3>
              <p className="mt-1 text-sm text-muted-foreground tnum">
                {productsPending ? "…" : `${formatNumber(outOfStock.length)} مورد در این صفحه`}
              </p>
            </div>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link href="/catalog/products">مدیریت موجودی</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
