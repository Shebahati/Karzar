"use client";

import { useMemo } from "react";
import { useProductsByIds } from "@/features/catalog/queries";
import { ProductCarousel } from "@/components/home/product-carousel";
import type { ProductDetail, SpecItem } from "@/types/product";

type AccessoryEntry = number | string | SpecItem;

function explicitId(item: AccessoryEntry): number | null {
  // Numeric strings can be OEM codes, not product IDs. Require a typed ID.
  const candidate = typeof item === "number" ? item :
    item && typeof item === "object" && item.key === "product_id" ? Number(item.value) : null;
  return typeof candidate === "number" && Number.isSafeInteger(candidate) && candidate > 0 ? candidate : null;
}

function parseAccessoryIds(raw: unknown): number[] {
  if (!Array.isArray(raw)) return [];
  return [...new Set((raw as AccessoryEntry[]).map(explicitId).filter((v): v is number => v !== null))];
}

function accessoryLabels(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const labels: string[] = [];
  for (const item of raw as AccessoryEntry[]) {
    if (explicitId(item) !== null) continue;
    if (typeof item === "string" && item.trim()) labels.push(item.trim());
    else if (item && typeof item === "object" && "key" in item && "value" in item &&
      typeof item.value === "string" && item.key !== "product_id" && item.value.trim()) {
      // Do not expose raw machine field names in the public accessory list.
      labels.push(item.value.trim());
    }
  }
  return [...new Set(labels)];
}

/** EPIC-1.7 / FE-002 — accessories slot; always visible; empty OK (Bible: surface honest empty). */
export function ProductAccessoriesSlot({ product }: { product: ProductDetail }) {
  const raw = product.specifications?.optional_accessories ?? [];

  const ids = useMemo(() => parseAccessoryIds(raw), [raw]);
  const labels = useMemo(() => accessoryLabels(raw), [raw]);
  const { data: products, isLoading } = useProductsByIds(ids);

  const hasProductCards = (products?.length ?? 0) > 0;
  const hasLabels = labels.length > 0;
  const pendingCards = ids.length > 0 && isLoading;
  const isEmpty = !hasProductCards && !hasLabels && !pendingCards;

  return (
    <section className="mt-12 sm:mt-20" aria-labelledby="pdp-accessories-heading">
      <h2
        id="pdp-accessories-heading"
        className="mb-5 flex items-center gap-2.5 text-lg font-bold text-foreground sm:text-xl"
      >
        <span className="h-6 w-1.5 rounded-full bg-primary" aria-hidden />
        لوازم جانبی پیشنهادی
      </h2>
      {isEmpty ? (
        <p
          className="rounded-2xl border border-dashed border-steel/20 bg-secondary/30 px-4 py-7 text-sm leading-7 text-muted-foreground"
          role="status"
        >
          {ids.length ? "لوازم جانبی مرتبط فعلاً قابل نمایش نیست." : "لوازم جانبی ثبت‌شده‌ای برای این محصول نیست."}
        </p>
      ) : null}
      {hasLabels ? (
        <ul className="list-inside list-disc space-y-2 rounded-2xl bg-secondary/40 px-4 py-4 text-sm text-foreground">
          {labels.map((label) => (
            <li key={label}>{label}</li>
          ))}
        </ul>
      ) : null}
      {hasProductCards || pendingCards ? (
        <ProductCarousel products={products ?? []} isLoading={isLoading} />
      ) : null}
    </section>
  );
}
