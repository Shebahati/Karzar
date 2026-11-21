"use client";

import { useMemo } from "react";
import { ProductCarousel } from "@/components/home/product-carousel";
import { SectionHeading } from "@/components/home/section-heading";
import { categoryHref } from "@/config/nav-groups";
import { useProducts } from "@/features/catalog/queries";
import { resolveCarouselCategory } from "@/features/home/resolve-carousel-category";
import {
  homeCarouselCandidateLimit,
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
  const limit = section.limit && section.limit > 0 ? section.limit : 12;
  const poolLimit = homeCarouselCandidateLimit(limit);

  // Resolve first; never send category_id=0 (which backend treats as all products).
  // Filter in SQL before pagination; defense-in-depth drops contradictory DTOs.
  const catalog = useProducts(
    { limit: poolLimit, sort: "newest", category_id: root?.id, in_stock: true },
    undefined,
    { enabled: Boolean(root?.id), keepPreviousData: false },
  );

  const products = selectVisibleHomeCarouselProducts(catalog.data?.data ?? [], limit);
  if (!root) return null;
  // An empty image-eligible pool is not a permission to display unrelated items.
  if (!catalog.isLoading && products.length === 0) return null;

  return (
    <section>
      <SectionHeading
        title={section.title || root.name}
        subtitle={section.subtitle}
        href={categoryHref(root)}
        hrefLabel={section.ctaLabel || "مشاهده همه"}
      />
      <ProductCarousel
        products={products}
        isLoading={catalog.isLoading}
        variant="featured"
      />
    </section>
  );
}
