"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { ChevronLeft, ChevronRight } from "react-iconly";
import { useCatalogParams } from "@/components/catalog/use-catalog-params";
import { CategoryVisualIcon } from "@/components/ui/category-visual-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { resolveCategoryIconUrl } from "@/config/category-icons";
import { filterNonEmptyTree, orderedTaxonomyRoots } from "@/config/nav-groups";
import { useCategoryTree } from "@/features/catalog/queries";
import { useBuyerNavigation } from "@/features/catalog/use-buyer-navigation";
import type {
  BuyerNavGroup,
  BuyerNavLink,
} from "@/config/buyer-navigation";
import { readHorizontalScrollEdges } from "@/lib/scroll-edges";
import { cn, formatNumber } from "@/lib/utils";
import type { CategoryTreeNode } from "@/types/category";

const DRAG_THRESHOLD = 6;

function buyerGroupForCategory(
  categoryId: number | undefined,
  groups: BuyerNavGroup[],
): string | null {
  if (categoryId == null) return null;
  const hit = groups.find((g) => g.categoryIds.includes(categoryId));
  return hit?.navigationKey ?? null;
}

/** Find the original L1 root even when an L2/L3 category is selected. */
function rootContainingCategory(
  roots: CategoryTreeNode[],
  categoryId: number | undefined,
): CategoryTreeNode | undefined {
  if (categoryId == null) return undefined;
  const contains = (node: CategoryTreeNode): boolean =>
    node.id === categoryId || (node.subcategories ?? []).some(contains);
  return roots.find(contains);
}

function CategoryOrbButton({
  node,
  label,
  active,
  onSelect,
  buttonRef,
}: {
  node: CategoryTreeNode;
  label?: string;
  active: boolean;
  onSelect: () => void;
  buttonRef?: (el: HTMLButtonElement | null) => void;
}) {
  return (
    <button
      ref={buttonRef}
      type="button"
      aria-pressed={active}
      onClick={onSelect}
      className={cn(
        "group flex w-[5.5rem] shrink-0 snap-start flex-col items-center outline-none sm:w-[6.25rem]",
        "focus-visible:rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#D02327]/25",
        !active &&
          "hover-fine:[&>span:first-of-type]:bg-karzar-50 hover-fine:[&>span:first-of-type]:text-foreground hover-fine:[&>span:first-of-type]:shadow-[0_8px_18px_-10px_rgba(208,35,39,0.10)]",
      )}
    >
      <span
        className={cn(
          "relative grid h-[4.25rem] w-[4.25rem] place-items-center overflow-visible rounded-full",
          "text-steel transition-[transform,background-color,box-shadow,ring-color,filter] duration-300 ease-out",
          "group-hover:scale-[1.04] group-hover:brightness-[1.03]",
          "sm:h-[4.75rem] sm:w-[4.75rem]",
          active
            ? // Selected: keep gray fill; distinctive soft brand-red ring
              "scale-[1.05] bg-[#F5F5F5] shadow-[0_8px_22px_rgba(208,35,39,0.12)] ring-2 ring-primary/55 group-hover:bg-[#F5F5F5] group-hover:shadow-[0_10px_24px_rgba(208,35,39,0.16)] group-hover:ring-primary/70"
            : "bg-[#F5F5F5] shadow-[0_6px_20px_rgba(0,0,0,0.05)] ring-1 ring-black/[0.04]",
        )}
      >
        <CategoryVisualIcon
          icon={resolveCategoryIconUrl(node) ?? node.icon}
          size={32}
          overflowTop
          color="#5E5F5E"
        />
      </span>
      <span
        className={cn(
          "mt-1.5 max-w-full text-center text-[11px] leading-snug tracking-tight transition-colors duration-300 sm:mt-2.5 sm:text-xs",
          active
            ? "font-black text-foreground group-hover:text-foreground"
            : "font-bold text-foreground/85 group-hover:text-foreground",
        )}
      >
        {label ?? node.name}
      </span>
      <span
        className={cn(
          "mt-0.5 text-[10px] transition-colors duration-300",
          active ? "font-bold text-steel" : "font-medium text-steel/80 group-hover:text-steel",
        )}
      >
        {formatNumber(node.product_count ?? 0)} محصول
      </span>
    </button>
  );
}

/**
 * Catalog L1 orbs as a horizontal RTL-aware carousel.
 * Single-select: sets URL `category` → API `category_id`. Second click clears (unless locked).
 *
 * Prefers RSC-passed `initialTree` so SSR HTML matches hydrated client
 * (avoids shimmer ↔ orbs hydration mismatch, same pattern as BrandStrip).
 */
export function RootCategoryCarousel({
  lockedCategoryId,
  initialTree = [],
}: {
  /** Hub pages: force-select this category’s L1 root even before URL sync. */
  lockedCategoryId?: number;
  /** RSC prefetch seed — keeps first paint stable across hydrate. */
  initialTree?: CategoryTreeNode[];
} = {}) {
  const { data, isLoading } = useCategoryTree();
  const { params, raw, setParams } = useCatalogParams();
  const tree = useMemo(
    () => (data?.length ? data : initialTree) ?? [],
    [data, initialTree],
  );
  const { model: buyerModel, resolveKey } = useBuyerNavigation(tree);
  const buyerGroups = buyerModel.groups;
  // Keep the original real L1 icon rail independent from the new 7-group
  // megamenu. Only actual live roots are selectable catalog filters.
  const catalogRoots = useMemo(
    () => orderedTaxonomyRoots(filterNonEmptyTree(tree)),
    [tree],
  );

  const selectedCategoryId = lockedCategoryId ?? params.category_id;
  const selectedRootId = rootContainingCategory(catalogRoots, selectedCategoryId)?.id ?? null;
  const activeBuyerKey = useMemo(() => {
    const requested = resolveKey(raw.get("buyer_group"));
    const selectedGroup = buyerGroupForCategory(selectedCategoryId, buyerGroups);
    // URL presentation state may outlive a category change via sidebar/deep link.
    // The real category filter must take precedence over an unrelated buyer group.
    if (selectedCategoryId != null) {
      const requestedMatchesCategory = buyerGroups.some(
        (group) =>
          group.navigationKey === requested && group.categoryIds.includes(selectedCategoryId),
      );
      return requestedMatchesCategory ? requested : selectedGroup;
    }
    return requested && buyerGroups.some((group) => group.navigationKey === requested)
      ? requested
      : null;
  }, [raw, selectedCategoryId, buyerGroups, resolveKey]);

  const activeBuyerGroup = useMemo(
    () => buyerGroups.find((group) => group.navigationKey === activeBuyerKey) ?? null,
    [activeBuyerKey, buyerGroups],
  );
  const requestedSection = raw.get("buyer_section");
  const focusedSections = activeBuyerGroup?.sections.filter(
    (section) => requestedSection == null || section.navigationKey === requestedSection,
  ) ?? [];
  const displayedSections = focusedSections.length
    ? focusedSections
    : (activeBuyerGroup?.sections ?? []);

  const trackRef = useRef<HTMLDivElement>(null);
  const orbRefs = useRef(new Map<string, HTMLButtonElement>());
  const didScrollToActive = useRef<string | null>(null);
  const [canScrollLeft, setCanScrollLeft] = useState(false);
  const [canScrollRight, setCanScrollRight] = useState(false);
  const [hasOverflow, setHasOverflow] = useState(false);

  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startScroll: number;
    moved: boolean;
    dragging: boolean;
  } | null>(null);
  const suppressClickRef = useRef(false);

  const updateEdges = useCallback(() => {
    const el = trackRef.current;
    if (!el) return;
    const edges = readHorizontalScrollEdges(el);
    setCanScrollLeft(edges.canScrollLeft);
    setCanScrollRight(edges.canScrollRight);
    setHasOverflow(edges.hasOverflow);
  }, []);

  useEffect(() => {
    const el = trackRef.current;
    if (!el) return;
    updateEdges();
    // Layout can settle after fonts/icons; re-measure next frames.
    const raf1 = requestAnimationFrame(() => {
      updateEdges();
      requestAnimationFrame(updateEdges);
    });
    const onScroll = () => updateEdges();
    el.addEventListener("scroll", onScroll, { passive: true });
    const ro = new ResizeObserver(() => updateEdges());
    ro.observe(el);
    // Also watch the first child — content width changes independently of the rail.
    const first = el.firstElementChild;
    if (first) ro.observe(first);
    return () => {
      cancelAnimationFrame(raf1);
      el.removeEventListener("scroll", onScroll);
      ro.disconnect();
    };
  }, [updateEdges, catalogRoots.length]);

  // Center the original L1 orb corresponding to a selected real category.
  useEffect(() => {
    if (selectedRootId == null || !catalogRoots.length) return;
    const key = String(selectedRootId);
    if (didScrollToActive.current === key) return;
    const btn = orbRefs.current.get(key);
    const track = trackRef.current;
    if (!btn || !track) return;
    didScrollToActive.current = key;
    requestAnimationFrame(() => {
      const trackBox = track.getBoundingClientRect();
      const btnBox = btn.getBoundingClientRect();
      const btnCenter = (btnBox.left + btnBox.right) / 2;
      const trackCenter = (trackBox.left + trackBox.right) / 2;
      const delta = btnCenter - trackCenter;
      if (Math.abs(delta) >= 1) {
        track.scrollBy({ left: delta, behavior: "smooth" });
      }
      updateEdges();
    });
  }, [selectedRootId, catalogRoots.length, updateEdges]);

  const step = useCallback((dir: 1 | -1) => {
    const el = trackRef.current;
    if (!el) return;
    const amount = Math.min(280, Math.max(160, el.clientWidth * 0.65));
    // Chromium already inverts scrollLeft under direction:rtl — do not negate.
    el.scrollBy({ left: dir * amount, behavior: "smooth" });
    // Edges update on scroll event; also nudge after the smooth scroll starts.
    requestAnimationFrame(updateEdges);
  }, [updateEdges]);

  const onPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    // Touch uses native overflow pan; custom drag is mouse/pen only.
    if (e.pointerType === "touch") return;
    if (e.button !== 0) return;
    const el = trackRef.current;
    if (!el) return;
    // A prior drag can set suppress without a following click — never leave it sticky.
    suppressClickRef.current = false;
    dragRef.current = {
      pointerId: e.pointerId,
      startX: e.clientX,
      startScroll: el.scrollLeft,
      moved: false,
      dragging: true,
    };
    // Capture only after the drag threshold so orb button clicks stay reliable.
  };

  const onPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    const el = trackRef.current;
    if (!drag?.dragging || !el || drag.pointerId !== e.pointerId) return;
    const dx = e.clientX - drag.startX;
    if (!drag.moved && Math.abs(dx) < DRAG_THRESHOLD) return;
    if (!drag.moved) {
      drag.moved = true;
      try {
        el.setPointerCapture(e.pointerId);
      } catch {
        /* ignore */
      }
    }
    // scrollLeft delta matches pointer delta in both LTR and RTL (Chromium).
    el.scrollLeft = drag.startScroll - dx;
  };

  const endDrag = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    const el = trackRef.current;
    if (!drag || drag.pointerId !== e.pointerId) return;
    if (drag.moved) suppressClickRef.current = true;
    dragRef.current = null;
    if (el?.hasPointerCapture(e.pointerId)) {
      el.releasePointerCapture(e.pointerId);
    }
    updateEdges();
  };

  const onClickCapture = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!suppressClickRef.current) return;
    suppressClickRef.current = false;
    e.preventDefault();
    e.stopPropagation();
  };

  const selectRoot = (root: CategoryTreeNode) => {
    if (lockedCategoryId != null) return;
    const toggledOff = selectedCategoryId === root.id;
    setParams({
      category: toggledOff ? null : root.id,
      buyer_group: null,
      buyer_section: null,
      roots: null,
    });
  };

  const selectRealCategory = (link: BuyerNavLink) => {
    setParams({
      buyer_group: activeBuyerKey ?? null,
      category: link.categoryId,
      roots: null,
    });
  };

  // Only shimmer when neither RSC seed nor query data is available.
  if (!catalogRoots.length && isLoading) {
    return (
      <div className="flex gap-3 h-scroll no-scrollbar pe-2 pt-2 pb-3 sm:gap-4 sm:pt-3 sm:pb-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="flex w-[5.5rem] shrink-0 flex-col items-center gap-2 sm:w-[6.25rem] sm:gap-2.5">
            <Skeleton className="h-[4.25rem] w-[4.25rem] rounded-full sm:h-[4.75rem] sm:w-[4.75rem]" />
            <Skeleton className="h-3 w-14 rounded-full" />
          </div>
        ))}
      </div>
    );
  }

  if (!catalogRoots.length) return null;

  return (
    <div className="min-w-0 w-full" data-testid="catalog-root-carousel">
      {lockedCategoryId == null && activeBuyerKey != null && (
        <div className="mb-1.5 flex items-end justify-end gap-3 sm:mb-3">
          <button
            type="button"
            className="text-xs font-bold text-primary transition-opacity hover:opacity-80"
            onClick={() => setParams({ buyer_group: null, buyer_section: null, category: null, roots: null })}
          >
            پاک کردن
          </button>
        </div>
      )}

      {/*
        Vertical padding lives on the scroll rail so scale + soft shadow of the
        selected orb are not clipped. overflow-x:auto forces y to auto in CSS,
        so padding (not overflow-y:visible) is the reliable fix.
        min-w-0 + w-full keeps the rail inside the page column so overflow scrolls
        inside the track instead of expanding the layout.
      */}
      <div className="relative min-w-0 w-full">
        <div
          ref={trackRef}
          aria-label="دسته‌های اصلی فروشگاه"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          onClickCapture={onClickCapture}
          className={cn(
            "no-scrollbar h-scroll flex w-full min-w-0 gap-3 overflow-x-auto overflow-y-hidden overscroll-x-contain scroll-smooth px-1 pt-2 pb-3 sm:gap-4 sm:pt-3 sm:pb-5",
            // touch-manipulation: allow vertical page scroll + horizontal rail pan.
            // Avoid touch-pan-x alone (traps vertical gestures on mobile).
            "md:snap-x md:snap-mandatory touch-manipulation select-none",
            "cursor-grab active:cursor-grabbing",
          )}
        >
          {catalogRoots.map((root) => (
            <CategoryOrbButton
              key={root.id}
              node={root}
              active={selectedRootId === root.id}
              onSelect={() => selectRoot(root)}
              buttonRef={(el) => {
                const key = String(root.id);
                if (el) orbRefs.current.set(key, el);
                else orbRefs.current.delete(key);
              }}
            />
          ))}
        </div>

        {hasOverflow && (
          <>
            {/* Physical right (−start in RTL): only when more content exists toward visual right. */}
            <button
              type="button"
              aria-label="به راست"
              disabled={!canScrollRight}
              onClick={() => step(1)}
              className={cn(
                "absolute -start-1 top-[2.55rem] z-10 hidden h-9 w-9 -translate-y-1/2 place-items-center rounded-full bg-card/95 text-steel shadow-[0_8px_20px_rgba(0,0,0,0.08)] backdrop-blur-sm transition-all duration-300 lg:grid sm:top-[2.8rem]",
                "hover:text-primary disabled:pointer-events-none disabled:opacity-0",
              )}
            >
              <ChevronRight set="light" size="small" />
            </button>
            {/* Physical left (−end in RTL): only when more content exists toward visual left. */}
            <button
              type="button"
              aria-label="به چپ"
              disabled={!canScrollLeft}
              onClick={() => step(-1)}
              className={cn(
                "absolute -end-1 top-[2.55rem] z-10 hidden h-9 w-9 -translate-y-1/2 place-items-center rounded-full bg-card/95 text-steel shadow-[0_8px_20px_rgba(0,0,0,0.08)] backdrop-blur-sm transition-all duration-300 lg:grid sm:top-[2.8rem]",
                "hover:text-primary disabled:pointer-events-none disabled:opacity-0",
              )}
            >
              <ChevronLeft set="light" size="small" />
            </button>
          </>
        )}
      </div>
      {activeBuyerGroup != null && lockedCategoryId == null ? (
        <section
          className="mt-3 rounded-xl border border-border/60 bg-card p-3 sm:p-4"
          aria-label={`دسته‌های ${activeBuyerGroup.label}`}
          data-testid="buyer-catalog-group-panel"
          data-active-buyer-group={activeBuyerGroup.navigationKey}
        >
          <p className="mb-2 text-sm font-bold text-foreground">
            دسته‌های «{activeBuyerGroup.label}»
          </p>
          {activeBuyerGroup.sections.length === 0 ? (
            <p className="mb-2 text-xs text-muted-foreground" data-testid="buyer-catalog-empty-group">
              فعلاً دسته‌ای با محصول فعال در این گروه وجود ندارد. فهرست محصولات زیر بر اساس این گروه فیلتر نشده است.
            </p>
          ) : selectedCategoryId == null ? (
            <p className="mb-2 text-xs text-muted-foreground">
              برای مشاهده محصولات این گروه، یکی از دسته‌های زیر را انتخاب کنید. تا آن زمان فهرست محصولات بدون فیلتر گروهی نمایش داده می‌شود.
            </p>
          ) : null}
          {requestedSection && focusedSections.length > 0 ? (
            <button
              type="button"
              className="mb-3 text-xs font-semibold text-primary hover:underline"
              onClick={() => setParams({ buyer_section: null })}
            >
              نمایش همه زیردسته‌های این گروه
            </button>
          ) : null}
          <div className="space-y-3">
            {displayedSections.map((section) => (
              <div key={section.navigationKey}>
                {section.label ? (
                  <h3 className="mb-1.5 text-xs font-bold text-foreground">
                    {section.label}
                  </h3>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  {section.links.map((link) => (
                    <button
                      key={link.navigationKey}
                      type="button"
                      onClick={() => selectRealCategory(link)}
                      data-testid={`buyer-category-${link.categoryId}`}
                      className={cn(
                        "rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors",
                        selectedCategoryId === link.categoryId
                          ? "border-primary bg-primary/10 text-primary"
                          : "border-border bg-secondary/60 text-foreground hover:border-primary/40",
                      )}
                    >
                      {link.label}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
