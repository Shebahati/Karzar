"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import * as Icons from "react-iconly";
import { ChevronLeft } from "react-iconly";
import { useCategoryTree } from "@/features/catalog/queries";
import { useBuyerNavigation } from "@/features/catalog/use-buyer-navigation";
import { SafeImage } from "@/components/ui/safe-image";
import { Skeleton } from "@/components/ui/skeleton";
import type { BuyerNavGroup } from "@/config/buyer-navigation";
import { buyerGroupImage, findCategoryInTree } from "@/components/navigation/buyer-group-entry-tile";
import { CONTENT_IMAGE_QUALITY } from "@/lib/cwv";
import { resolveCategoryImage } from "@/lib/category-images";
import { cn, formatNumber } from "@/lib/utils";
import { useMotionSafe } from "@/lib/use-motion-safe";

function CategoryIcon({ name }: { name?: string }) {
  const Cmp = (name && (Icons as Record<string, unknown>)[name]) || Icons.Category;
  const Icon = Cmp as typeof Icons.Category;
  return <Icon size="large" set="bold" primaryColor="#5E5F5E" />;
}

function BuyerGroupTile({
  group,
  tree,
  index,
}: {
  group: BuyerNavGroup;
  tree: import("@/types/category").CategoryTreeNode[];
  index: number;
}) {
  const highlight = group.highlight;
  const iconNode = findCategoryInTree(tree, group.iconCategoryId);
  const imageUrl = buyerGroupImage(tree, group) ?? (iconNode ? resolveCategoryImage(iconNode) : undefined);
  const motionSafe = useMotionSafe();

  return (
    <motion.div
      initial={motionSafe ? { opacity: 0, y: 22 } : false}
      whileInView={motionSafe ? { opacity: 1, y: 0 } : undefined}
      viewport={{ once: true, amount: 0.3 }}
      transition={{ duration: 0.45, delay: Math.min(index * 0.04, 0.32), ease: "easeOut" }}
    >
      <Link
        href={group.primaryHref}
        data-testid={`buyer-home-tile-${group.navigationKey}`}
        className={cn(
          "group flex h-full flex-col overflow-hidden rounded-2xl border bg-card shadow-soft transition-all duration-300",
          "hover:-translate-y-1 hover:shadow-glass",
          highlight
            ? "border-primary/30 hover:border-primary/45"
            : "border-border/55 hover:border-steel/35",
        )}
      >
        <span
          className={cn(
            "relative block aspect-[4/3] w-full overflow-hidden sm:aspect-[5/4]",
            highlight ? "bg-primary/5" : "bg-secondary/80",
          )}
        >
          {imageUrl ? (
            <SafeImage
              src={imageUrl}
              alt=""
              fill
              quality={CONTENT_IMAGE_QUALITY}
              sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
              className="object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
              unoptimized={imageUrl.startsWith("http")}
              fallback={
                <span className="grid h-full w-full place-items-center">
                  <CategoryIcon name={iconNode?.icon} />
                </span>
              }
            />
          ) : (
            <span className="grid h-full w-full place-items-center">
              <CategoryIcon name={iconNode?.icon} />
            </span>
          )}
          <span
            aria-hidden
            className="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-black/15 to-transparent"
          />
        </span>

        <span className="flex min-w-0 flex-1 flex-col gap-1 px-4 py-3.5 sm:px-5 sm:py-4">
          {highlight && (
            <span className="text-[10px] font-bold tracking-normal text-primary">اولویت کارگاه</span>
          )}
          <span className="line-clamp-2 text-sm font-bold leading-6 text-foreground sm:text-base sm:leading-7">
            {group.label}
          </span>
          <span className="flex items-center justify-between gap-2 text-xs text-steel">
            <span>{formatNumber(group.productCount)} محصول</span>
            <span className="flex items-center gap-0.5 font-bold text-primary opacity-0 transition-opacity duration-300 group-hover:opacity-100">
              ورود
              <ChevronLeft size="small" set="light" primaryColor="#D02327" />
            </span>
          </span>
        </span>
      </Link>
    </motion.div>
  );
}

/** Buyer-centric Phase-1 groups — links land on real category hubs. */
export function CategoryGrid() {
  const { data: tree = [], isLoading } = useCategoryTree();
  const { model, source, isLoading: navLoading } = useBuyerNavigation(tree);

  if (isLoading || navLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3">
        {Array.from({ length: 7 }).map((_, i) => (
          <Skeleton key={i} className="aspect-[4/3] w-full rounded-2xl sm:min-h-[280px]" />
        ))}
      </div>
    );
  }

  if (!model.groups.length) return null;

  return (
    <div
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3"
      data-testid="buyer-home-grid"
      data-nav-source={source}
    >
      {model.groups.map((group, i) => (
        <BuyerGroupTile key={group.navigationKey} group={group} tree={tree} index={i} />
      ))}
    </div>
  );
}
