"use client";

import { useMemo } from "react";
import { ProductCarousel } from "@/components/home/product-carousel";
import { SectionHeading } from "@/components/home/section-heading";
import { categoryHref } from "@/config/nav-groups";
import { useProducts, useProductsByIds } from "@/features/catalog/queries";
import { resolveCarouselCategory } from "@/features/home/resolve-carousel-category";
import {
  homeCarouselCandidateLimit,
  selectCuratedHomeCarouselProducts,
  selectVisibleHomeCarouselProducts,
} from "@/features/home/home-carousel-selection";
import type { CategoryCarouselSection } from "@/types/home-layout";
import type { CategoryTreeNode } from "@/types/category";

export function HomeCategoryCarousel({
  section,
  tree,
}: {
  section: CategoryCarouselSection;
  tree: CategoryTreeNode[];
}) {
  const root = useMemo(() => resolveCarouselCategory(tree, section), [tree, section]);
  const isManual = section.selectionMode === "manual";
  const selectedIds = isManual ? (section.productIds ?? []) : [];
  const selected = useProductsByIds(selectedIds);
  const limit = section.limit && section.limit > 0 ? section.limit : 12;
  const poolLimit = homeCarouselCandidateLimit(limit);

  // Resolve first; never send category_id=0 (which backend treats as all products).
  // Filter in SQL before pagination; defense-in-depth drops contradictory DTOs.
  const catalog = useProducts(
    { limit: poolLimit, sort: "newest", category_id: root?.id, in_stock: true },
    undefined,
    { enabled: !isManual && Boolean(root?.id), keepPreviousData: false },
  );

  const products = isManual
    ? selectCuratedHomeCarouselProducts(selectedIds, selected.data, limit)
    : selectVisibleHomeCarouselProducts(catalog.data?.data ?? [], limit);
  if (!isManual && !root) return null;
  if (isManual && selectedIds.length === 0) return null;
  const loading = isManual ? selected.isLoading : catalog.isLoading;
  const failed = isManual ? selected.isError : catalog.isError;
  const heading = (
    <SectionHeading
      title={section.title || root?.name || "محصولات منتخب"}
      subtitle={section.subtitle}
      href={isManual ? "/catalog" : categoryHref(root!)}
      hrefLabel={section.ctaLabel || "مشاهده همه"}
    />
  );
  if (failed) {
    return (
      <section>
        {heading}
        <div role="alert" className="rounded-xl border border-border/60 p-5 text-sm text-muted-foreground">
          دریافت محصولات این بخش ناموفق بود. دسته‌بندی همچنان در دسترس است.
          <button
            type="button"
            className="ms-3 font-semibold text-primary underline"
            onClick={() => void (isManual ? selected.refetch() : catalog.refetch())}
          >
            تلاش دوباره
          </button>
        </div>
      </section>
    );
  }
  // An empty image-eligible pool is not a permission to display unrelated items.
  if (!loading && products.length === 0) return null;

  return (
    <section>
      {heading}
      <ProductCarousel
        products={products}
        isLoading={loading}
        variant="featured"
      />
    </section>
  );
}
