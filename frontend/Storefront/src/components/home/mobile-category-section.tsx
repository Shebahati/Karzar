"use client";

import Link from "next/link";
import { useMemo } from "react";
import { ChevronLeft } from "react-iconly";
import {
  MobileCategoryCard,
  MobileCategoryCardSkeleton,
} from "@/components/category/mobile-category-card";
import { useCategoryTree } from "@/features/catalog/queries";
import { buildBuyerNavigation } from "@/config/buyer-navigation";
import { findCategoryInTree } from "@/components/navigation/buyer-group-entry-tile";
import { cn } from "@/lib/utils";
import type { CategoryTreeNode } from "@/types/category";

const SKELETON_L1 = 7;

/**
 * Mobile-only buyer-group section for the home page (Phase-1 navigation).
 */
export function MobileCategorySection({
  className,
  initialTree = [],
}: {
  className?: string;
  initialTree?: CategoryTreeNode[];
}) {
  const { data, isLoading } = useCategoryTree();

  const tree = useMemo(
    () => (data?.length ? data : initialTree) ?? [],
    [data, initialTree],
  );
  const model = useMemo(() => buildBuyerNavigation(tree), [tree]);

  const waiting = isLoading && tree.length === 0;

  return (
    <section
      aria-labelledby="home-mobile-categories-heading"
      className={cn("relative max-w-full overflow-x-clip md:hidden", className)}
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 -top-4 bottom-0 -z-10 overflow-hidden"
      >
        <div className="absolute inset-0 bg-gradient-to-b from-[#F0F0F1] via-[#F5F5F6]/85 to-transparent" />
        <div className="absolute start-[12%] top-6 h-36 w-36 rounded-full bg-[radial-gradient(circle,rgba(94,95,94,0.07)_0%,transparent_70%)]" />
        <div className="absolute end-[8%] top-16 h-28 w-40 rounded-full bg-[radial-gradient(ellipse,rgba(208,35,39,0.04)_0%,transparent_72%)]" />
      </div>

      <div className="mb-4 flex items-end justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5">
            <span
              className="h-6 w-1.5 shrink-0 rounded-full bg-gradient-to-b from-[#D02327] via-[#D02327] to-[#D02327]/35 shadow-[0_4px_10px_-4px_rgba(208,35,39,0.55)]"
              aria-hidden
            />
            <h2
              id="home-mobile-categories-heading"
              className="type-section tracking-tight text-foreground"
            >
              دسته‌بندی محصولات
            </h2>
          </div>
          <p className="type-lede mt-1.5 ps-4 text-muted-foreground">
            گروه‌های خریدارمحور Phase 1
          </p>
        </div>

        <Link
          href="/catalog"
          className={cn(
            "group flex shrink-0 items-center gap-0.5 rounded-full pb-0.5",
            "px-2.5 py-1 text-xs font-bold text-primary",
            "bg-primary/[0.06] ring-1 ring-inset ring-primary/10",
          )}
        >
          همه
          <ChevronLeft size="small" set="light" primaryColor="#D02327" />
        </Link>
      </div>

      <div
        className="grid grid-cols-2 gap-3 xs:gap-3.5"
        data-testid="buyer-mobile-home-grid"
      >
        {waiting
          ? Array.from({ length: SKELETON_L1 }).map((_, i) => (
              <MobileCategoryCardSkeleton key={i} />
            ))
          : model.groups.map((group) => {
              const iconNode = findCategoryInTree(tree, group.iconCategoryId);
              return (
                <MobileCategoryCard
                  key={group.navigationKey}
                  href={group.primaryHref}
                  name={group.label}
                  count={group.productCount}
                  icon={iconNode?.icon ?? iconNode?.slug}
                  className={group.highlight ? "ring-primary/25" : undefined}
                />
              );
            })}
      </div>

      {model.legacyAccess.length > 0 ? (
        <div className="mt-5 border-t border-border/50 pt-4">
          <p className="mb-2 text-xs font-bold text-muted-foreground">دسته‌های قدیمی در انتظار بازطبقه‌بندی</p>
          <ul className="flex flex-wrap gap-2">
            {model.legacyAccess.map((link) => (
              <li key={link.navigationKey}>
                <Link
                  href={link.href}
                  className="rounded-full bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground"
                  data-testid={`legacy-access-${link.categoryId}`}
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
