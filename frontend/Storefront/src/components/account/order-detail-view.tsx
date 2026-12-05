"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, Download } from "react-iconly";
import { Container } from "@/components/ui/container";
import { Button } from "@/components/ui/button";
import { SafeImage } from "@/components/ui/safe-image";
import { FAMILY_IMAGE_CAPTION, productImageAlt } from "@/lib/product-image";
import type { ProductImageRole } from "@/types/product";
import { Skeleton } from "@/components/ui/skeleton";
import { OrderTimeline } from "@/components/orders/order-timeline";
import { useOrderTracking, useMyOrders } from "@/features/orders/queries";
import { useProductsByIds } from "@/features/catalog/queries";
import { downloadOrderDocumentFromTracking } from "@/services/order-invoice";
import { formatNumber, formatToman, toPersianDigits } from "@/lib/utils";

export function OrderDetailView({ trackingCode }: { trackingCode: string }) {
  const { data, isPending, isError, refetch } = useOrderTracking(trackingCode);
  const { data: ordersData } = useMyOrders({ limit: 50 });
  const [busy, setBusy] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const productIds = useMemo(
    () => (data?.items ?? []).map((item) => item.product_id),
    [data?.items],
  );
  const productsQuery = useProductsByIds(productIds);
  const productsById = useMemo(() => {
    const map = new Map<
      number,
      {
        name: string;
        thumbnail: string | null;
        thumbnail_image_role?: ProductImageRole;
        base_price: string | null;
        sku: string;
        original_price: string | null;
        discount_percent: number | null;
      }
    >();
    for (const p of productsQuery.data ?? []) {
      map.set(p.id, {
        name: p.name,
        thumbnail: p.thumbnail,
        thumbnail_image_role: p.thumbnail_image_role,
        base_price: p.base_price,
        sku: p.sku,
        original_price: p.original_price ?? null,
        discount_percent: p.discount_percent ?? null,
      });
    }
    return map;
  }, [productsQuery.data]);

  const summary = useMemo(
    () => ordersData?.data.find((o) => o.tracking_code === trackingCode) ?? null,
    [ordersData?.data, trackingCode],
  );

  const handleDownload = async () => {
    if (!data || busy) return;
    setDownloadError(null);
    setBusy(true);
    try {
      const products = Object.fromEntries(
        [...productsById.entries()].map(([id, p]) => [
          id,
          {
            name: p.name,
            sku: p.sku,
            originalPrice: p.original_price,
            discountPercent: p.discount_percent,
          },
        ]),
      );
      await downloadOrderDocumentFromTracking(data, {
        summary,
        products,
        kind: data.mode === "inquiry" ? "proforma" : "invoice",
      });
    } catch (err) {
      const code = err instanceof Error ? err.message : "";
      setDownloadError(
        code === "POPUP_BLOCKED"
          ? "پنجره فاکتور مسدود شد. اجازه پاپ‌آپ را فعال کنید و دوباره بزنید."
          : code === "MISSING_BUYER_ADDRESS"
            ? "برای صدور فاکتور، آدرس و کد پستی را در حساب کاربری تکمیل کنید."
            : "دانلود فاکتور ناموفق بود. دوباره تلاش کنید.",
      );
    } finally {
      setBusy(false);
    }
  };

  const downloadLabel =
    data?.mode === "inquiry" ? "دانلود پیش‌فاکتور" : "دانلود فاکتور";

  return (
    <Container className="py-8 lg:py-12">
      <Link
        href={`/account/orders?mode=${data?.mode === "inquiry" ? "inquiry" : "purchase"}`}
        className="inline-flex items-center gap-1 text-sm font-medium text-primary"
      >
        <ArrowRight size="small" set="light" primaryColor="#D02327" />
        بازگشت به سفارش‌ها
      </Link>

      <h1 className="mt-4 text-2xl font-bold text-foreground">جزئیات سفارش</h1>

      {isPending && (
        <div className="mt-8 space-y-3">
          <Skeleton className="h-24 w-full rounded-xl" />
          <Skeleton className="h-40 w-full rounded-xl" />
        </div>
      )}

      {isError && (
        <div className="mt-8 rounded-xl bg-card p-8 text-center shadow-soft">
          <p className="text-sm text-destructive">سفارش یافت نشد یا بارگذاری ناموفق بود.</p>
          <Button className="mt-4" onClick={() => void refetch()}>
            تلاش مجدد
          </Button>
        </div>
      )}

      {data && (
        <div className="mt-8 space-y-6">
          <div className="rounded-xl bg-card p-6 shadow-soft">
            <p className="text-sm text-muted-foreground">کد پیگیری</p>
            <p className="mt-1 text-lg font-medium tnum" dir="ltr">
              {data.tracking_code}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <span className="rounded-md bg-accent px-3 py-1 text-xs font-medium text-accent-foreground">
                {data.status_label}
              </span>
              <span className="rounded-md bg-secondary px-3 py-1 text-xs font-medium">
                {data.mode === "inquiry" ? "استعلام" : "خرید"}
              </span>
            </div>
            <p className="mt-3 text-xs text-muted-foreground">
              {new Date(data.created_at).toLocaleDateString("fa-IR")}
            </p>

            {data.mode === "purchase" && data.shipping_method_label && (
              <div className="mt-4 space-y-1 border-t border-border pt-4 text-sm">
                <p>
                  <span className="text-muted-foreground">روش ارسال: </span>
                  <span className="font-medium">{data.shipping_method_label}</span>
                </p>
                {data.shipping_cost_label && (
                  <p>
                    <span className="text-muted-foreground">هزینه ارسال: </span>
                    <span>{data.shipping_cost_label}</span>
                  </p>
                )}
                {data.postal_tracking_code && (
                  <p className="tnum">
                    <span className="text-muted-foreground">کد رهگیری: </span>
                    {toPersianDigits(data.postal_tracking_code)}
                  </p>
                )}
              </div>
            )}

            {data.items?.length ? (
              <ul className="mt-4 space-y-3 border-t border-border pt-4">
                {data.items.map((item) => {
                  const product = productsById.get(item.product_id);
                  const name = product?.name ?? `کالای #${formatNumber(item.product_id)}`;
                  const thumb = product?.thumbnail;
                  return (
                    <li
                      key={`${item.product_id}-${item.quantity}`}
                      className="flex items-center gap-3 text-sm"
                    >
                      <Link
                        href={`/product/${item.product_id}`}
                        className="relative h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-secondary"
                      >
                        <SafeImage
                          src={thumb ?? ""}
                          alt={productImageAlt(name, product?.thumbnail_image_role)}
                          fill
                          sizes="56px"
                          className="object-contain p-1"
                          fallback={
                            <span className="grid h-full place-items-center text-[10px] text-muted-foreground">
                              بدون تصویر
                            </span>
                          }
                        />
                      </Link>
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/product/${item.product_id}`}
                          className="line-clamp-2 font-medium text-foreground hover:text-primary"
                        >
                          {name}
                        </Link>
                        {product?.thumbnail_image_role === "family_representative" && (
                          <p data-testid="secondary-family-caption" className="mt-1 text-[11px] leading-5 text-steel">
                            {FAMILY_IMAGE_CAPTION}
                          </p>
                        )}
                        {item.unit_price && (
                          <p className="mt-0.5 text-xs text-muted-foreground tnum">
                            {formatToman(item.unit_price)}
                          </p>
                        )}
                      </div>
                      <span className="shrink-0 text-muted-foreground tnum">
                        ×{formatNumber(item.quantity)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : null}
          </div>

          {data.timeline?.length ? (
            <div className="rounded-xl bg-card p-6 shadow-soft">
              <h2 className="mb-1 font-medium text-foreground">
                وضعیت سفارش
                {data.timeline_estimated ? (
                  <span className="ms-2 text-xs font-normal text-muted-foreground">(تخمینی)</span>
                ) : null}
              </h2>
              <OrderTimeline
                events={data.timeline}
                estimated={Boolean(data.timeline_estimated)}
              />
            </div>
          ) : null}

          {(data.shipments?.length ?? 0) > 0 && (
            <div className="rounded-xl bg-card p-6 shadow-soft">
              <h2 className="mb-4 text-base font-bold">وضعیت ارسال</h2>
              <ul className="space-y-5">
                {data.shipments?.map((shipment) => (
                  <li key={shipment.id} className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-md bg-accent px-2 py-1 text-xs font-medium">
                        {shipment.status_label}
                      </span>
                      {shipment.service_name && (
                        <span className="text-xs text-muted-foreground">{shipment.service_name}</span>
                      )}
                    </div>
                    {shipment.tracking_code && (
                      <p className="text-sm tnum" dir="ltr">
                        کد رهگیری: {toPersianDigits(shipment.tracking_code)}
                      </p>
                    )}
                    {shipment.events.length > 0 && (
                      <ol className="space-y-2 border-s border-border ps-4">
                        {shipment.events.map((event, idx) => (
                          <li key={`${shipment.id}-${idx}`}>
                            <p className="text-sm font-medium">{event.status_label}</p>
                            {event.description && (
                              <p className="text-xs text-muted-foreground">{event.description}</p>
                            )}
                            {event.occurred_at && (
                              <p className="text-[11px] text-muted-foreground tnum">
                                {new Date(event.occurred_at).toLocaleString("fa-IR")}
                              </p>
                            )}
                          </li>
                        ))}
                      </ol>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {downloadError && (
            <p className="text-sm text-destructive" role="alert">
              {downloadError}
            </p>
          )}

          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <Button
                className="gap-2"
                disabled={busy}
                onClick={() => void handleDownload()}
              >
                <Download set="bold" size="small" />
                {busy ? "در حال ساخت…" : downloadLabel}
              </Button>
              <Link href="/contact">
                <Button variant="ghost">پشتیبانی</Button>
              </Link>
            </div>
            <p className="text-[13px] leading-5 text-muted-foreground">
              جهت دریافت فاکتور رسمی تماس بگیرید
            </p>
          </div>
        </div>
      )}
    </Container>
  );
}
