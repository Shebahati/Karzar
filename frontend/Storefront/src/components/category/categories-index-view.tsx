"use client";

import { useMemo } from "react";
import Link from "next/link";
import { Category, ChevronLeft } from "react-iconly";
import {
  MobileCategoryCard,
  MobileCategoryCardSkeleton,
} from "@/components/category/mobile-category-card";
import { Container } from "@/components/ui/container";
import {
  CATEGORY_ICON_BY_SLUG,
  resolveCategoryIconUrl,
} from "@/config/category-icons";
import { categoryIndexCardCapacity, resolveCategoryIndexEntries } from "@/lib/category-index-routing";
import { env } from "@/config/env";
import { categoryHref } from "@/config/nav-groups";
import { useCategoryTree } from "@/features/catalog/queries";
import type { CategoryTreeNode } from "@/types/category";

type CategoryCard = {
  key: string;
  name: string;
  href: string;
  icon: string | null;
  count: number | null;
};

/**
 * Dedicated L1 categories screen for bottom-nav «محصولات».
 * Live category targets in merchandising order + designed icons — no invented fallback URLs.
 */
export function CategoriesIndexView({
  initialTree = [],
}: {
  initialTree?: CategoryTreeNode[];
}) {
  const { data: tree, isLoading } = useCategoryTree(initialTree);
  const resolvedTree = tree?.length ? tree : initialTree;

  const cards = useMemo<CategoryCard[]>(() => {
    return resolveCategoryIndexEntries(resolvedTree, env.USE_MOCK).map(({ key, name, config: c, live }) => {
      const icon =
        CATEGORY_ICON_BY_SLUG[c.iconSlug] ??
        CATEGORY_ICON_BY_SLUG[c.slug] ??
        resolveCategoryIconUrl(live) ??
        resolveCategoryIconUrl({ name: c.name, slug: c.slug });
      return {
        key,
        name,
        href: categoryHref(live),
        icon,
        count: live.product_count ?? null,
      };
    });
  }, [resolvedTree]);

  const waiting = isLoading && resolvedTree.length === 0;

  return (
    <div className="relative min-h-[60vh] overflow-x-clip overflow-y-visible bg-background">
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-b from-[#F7F7F7] via-background to-background" />
        <div className="absolute -start-24 top-10 h-56 w-56 rounded-full bg-primary/[0.05] blur-3xl" />
        <div className="absolute -end-16 top-40 h-44 w-44 rounded-full bg-[#5E5F5E]/[0.06] blur-3xl" />
      </div>

      <Container className="py-6 sm:py-8 lg:py-10">
        <header className="mb-6 sm:mb-8">
          <div className="flex items-center gap-3">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-primary/[0.08] text-primary ring-1 ring-inset ring-primary/10">
              <Category set="bold" size="medium" primaryColor="currentColor" />
            </span>
            <div className="min-w-0">
              <h1 className="type-section text-foreground">محصولات</h1>
              <p className="type-lede mt-1 text-muted-foreground">
                دسته‌بندی‌های اصلی ابزار صنعتی کارزار
              </p>
            </div>
          </div>

          <Link
            href="/catalog"
            className="mt-4 inline-flex items-center gap-0.5 text-xs font-bold text-primary"
          >
            مشاهده همه محصولات
            <ChevronLeft size="small" set="light" />
          </Link>
        </header>

        {waiting ? (
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: categoryIndexCardCapacity(env.USE_MOCK) }).map((_, i) => (
              <MobileCategoryCardSkeleton key={i} />
            ))}
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 sm:gap-3 lg:grid-cols-3 lg:gap-3.5">
            {cards.map((card) => (
              <li key={card.key}>
                <MobileCategoryCard
                  name={card.name}
                  href={card.href}
                  icon={card.icon}
                  count={card.count}
                  showChevron
                />
              </li>
            ))}
          </ul>
        )}
      </Container>
    </div>
  );
}
