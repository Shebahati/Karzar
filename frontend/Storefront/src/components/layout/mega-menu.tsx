"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Search } from "react-iconly";
import { useCategoryTree } from "@/features/catalog/queries";
import { Skeleton } from "@/components/ui/skeleton";
import {
  buildBuyerNavigation,
  filterBuyerNavigationByQuery,
  type BuyerNavGroup,
} from "@/config/buyer-navigation";
import { cn, formatNumber } from "@/lib/utils";

interface MegaMenuProps {
  open: boolean;
  onNavigate: () => void;
  onClose: () => void;
}

/**
 * Desktop mega menu — Phase-1 buyer groups (presentation keys) linking to real categories.
 */
export function MegaMenu({ open, onNavigate, onClose }: MegaMenuProps) {
  return (
    <AnimatePresence>
      {open && <MegaMenuContent key="buyer-mega-menu" onNavigate={onNavigate} onClose={onClose} />}
    </AnimatePresence>
  );
}

/** Mount per opening so query and selection reset without effect-driven state writes. */
function MegaMenuContent({ onNavigate, onClose }: Omit<MegaMenuProps, "open">) {
  const { data: tree = [], isLoading, isError } = useCategoryTree();
  const navigation = useMemo(() => buildBuyerNavigation(tree), [tree]);
  const [activeGroupKey, setActiveGroupKey] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const searchId = useId();
  const panelRef = useRef<HTMLDivElement>(null);

  const groups = navigation.groups;

  useEffect(() => {
    const panel = panelRef.current;
    const focusables = () =>
      panel
        ? Array.from(
            panel.querySelectorAll<HTMLElement>(
              'button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])',
            ),
          )
        : [];
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        document.getElementById("karzar-mega-menu-trigger")?.focus();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    const search = document.getElementById(searchId);
    search?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, searchId]);

  const activeGroup = useMemo(() => {
    const selectedKey = activeGroupKey ?? groups[0]?.navigationKey;
    return selectedKey
      ? filterBuyerNavigationByQuery(navigation, selectedKey, query)
      : null;
  }, [navigation, activeGroupKey, query, groups]);

  return (
        <motion.div
          id="karzar-mega-menu"
          ref={panelRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby="karzar-mega-menu-trigger"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15, ease: "easeOut" }}
          className="absolute inset-x-0 top-full z-40 hidden lg:block"
        >
          <div className="h-2 w-full" aria-hidden />
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="mx-auto max-w-[1320px] px-5 sm:px-6 lg:px-8"
          >
            <div
              className={cn(
                "max-h-[min(36rem,calc(100dvh-6.5rem))] overflow-hidden rounded-2xl",
                "border border-steel/10 bg-white shadow-elevated",
              )}
            >
              {isError && tree.length === 0 ? (
                <p className="p-8 text-sm text-[#5E5F5E]" role="alert">
                  دریافت دسته‌بندی‌ها با مشکل مواجه شد. دوباره تلاش کنید.
                </p>
              ) : isLoading ? (
                <div className="flex min-h-72">
                  <div className="w-64 space-y-2 border-e border-steel/15 p-4">
                    {Array.from({ length: 7 }).map((_, i) => (
                      <Skeleton key={i} className="h-10 w-full rounded-xl" />
                    ))}
                  </div>
                  <div className="flex-1 space-y-3 p-6">
                    <Skeleton className="h-6 w-40" />
                    <Skeleton className="h-4 w-full" />
                  </div>
                </div>
              ) : groups.length === 0 ? (
                <p className="p-8 text-sm text-[#5E5F5E]">دسته‌بندی‌ای یافت نشد.</p>
              ) : (
                <div className="flex max-h-[min(36rem,calc(100dvh-6.5rem))] min-h-[320px]">
                  <aside
                    className="w-72 shrink-0 overflow-y-auto overscroll-contain border-e border-steel/10 bg-[#F7F7F7] py-2"
                    data-testid="buyer-mega-menu-groups"
                  >
                    {groups.map((group) => {
                      const active = activeGroup?.navigationKey === group.navigationKey;
                      return (
                        <button
                          key={group.navigationKey}
                          type="button"
                          data-testid={`buyer-group-${group.navigationKey}`}
                          onMouseEnter={() => setActiveGroupKey(group.navigationKey)}
                          onFocus={() => setActiveGroupKey(group.navigationKey)}
                          className={cn(
                            "flex w-full items-center justify-between gap-2 px-4 py-3 text-start text-sm transition-colors",
                            active
                              ? "bg-white font-bold text-[#1f1f1f] shadow-[inset_-3px_0_0_0_#D02327]"
                              : "font-semibold text-[#3a3a3a] hover:bg-white/80 hover:text-[#D02327]",
                          )}
                        >
                          <span className="truncate">{group.label}</span>
                          <ArrowLeft size="small" set="light" primaryColor="currentColor" />
                        </button>
                      );
                    })}
                    {navigation.legacyAccess.length > 0 ? (
                      <div className="mt-3 border-t border-steel/15 px-3 pt-3">
                        <p className="px-1 pb-2 text-[11px] font-bold text-[#5E5F5E]">
                          دسته‌های قدیمی در انتظار بازطبقه‌بندی
                        </p>
                        <ul className="space-y-1">
                          {navigation.legacyAccess.map((link) => (
                            <li key={link.navigationKey}>
                              <Link
                                href={link.href}
                                onClick={onNavigate}
                                data-testid={`legacy-access-${link.categoryId}`}
                                className="block truncate rounded-lg px-2 py-2 text-xs font-semibold text-[#3d3d3d] hover:bg-white hover:text-[#D02327]"
                              >
                                {link.label}
                              </Link>
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </aside>

                  <div className="flex min-h-0 min-w-0 flex-1 flex-col bg-white">
                    {activeGroup && (
                      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-steel/10 px-6 py-3">
                        <div>
                          <p className="text-sm font-bold text-[#1a1a1a]">{activeGroup.label}</p>
                          <p className="text-[11px] font-medium text-[#5E5F5E]">
                            {formatNumber(activeGroup.productCount)} محصول فعال در دسته‌های این گروه
                          </p>
                        </div>
                        <div className="relative min-w-[200px] max-w-xs flex-1">
                          <span className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-[#5E5F5E]">
                            <Search size="small" set="light" primaryColor="currentColor" />
                          </span>
                          <input
                            id={searchId}
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                            placeholder="جستجو در این گروه…"
                            aria-label="جستجو در منوی دسته‌بندی"
                            className="h-10 w-full rounded-xl border border-steel/15 bg-[#F7F7F7] ps-9 pe-3 text-base text-[#2a2a2a] outline-none placeholder:text-[#8a8a8a] focus:bg-white focus:ring-2 focus:ring-steel/25"
                          />
                        </div>
                      </div>
                    )}
                    <div
                      className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-6"
                      data-testid="buyer-mega-menu-panel"
                      data-active-buyer-group={activeGroup?.navigationKey ?? ""}
                    >
                      {!activeGroup ? (
                        <p className="text-sm text-[#5E5F5E]">دسته‌بندی‌ای یافت نشد.</p>
                      ) : activeGroup.sections.length === 0 ? (
                        <p className="text-sm text-[#5E5F5E]">
                          {query.trim()
                            ? "دسته‌ای مطابق جست‌وجوی شما یافت نشد."
                            : "فعلاً دسته‌ای با محصول فعال در این گروه وجود ندارد."}
                        </p>
                      ) : (
                        <BuyerGroupPanel group={activeGroup} onNavigate={onNavigate} />
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        </motion.div>
  );
}

function BuyerGroupPanel({
  group,
  onNavigate,
}: {
  group: BuyerNavGroup;
  onNavigate: () => void;
}) {
  return (
    <div className="space-y-8">
      <motion.div
        className="grid grid-cols-2 gap-x-8 gap-y-6 xl:grid-cols-3"
        layout={false}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.18 }}
      >
        {group.sections.map((section) => (
          <motion.div
            key={section.navigationKey}
            className="min-w-0 md:col-span-2 xl:col-span-3"
            layout={false}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.15, delay: 0.02 }}
          >
            {section.label ? (
              <p
                className="mb-3 text-sm font-bold text-[#2a2a2a]"
                data-testid={`buyer-section-${section.navigationKey}`}
              >
                {section.label}
              </p>
            ) : null}
            <ul
              className={cn(
                "gap-x-6 gap-y-2",
                section.label
                  ? "columns-2 xl:columns-3"
                  : "grid grid-cols-2 xl:grid-cols-3",
              )}
            >
              {section.links.map((link) => (
                <li key={link.navigationKey} className="mb-2 break-inside-avoid">
                  <Link
                    href={link.href}
                    onClick={onNavigate}
                    className="block truncate text-sm font-medium text-[#4a4a4a] transition-colors hover:text-[#D02327]"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </motion.div>
        ))}
      </motion.div>
      {group.primaryHref && group.sections.some((section) => section.links.length > 0) ? (
        <Link
          href={group.primaryHref}
          onClick={onNavigate}
          className="inline-flex text-xs font-bold text-[#D02327] hover:underline"
        >
          مشاهده و انتخاب دسته‌های {group.label}
        </Link>
      ) : null}
    </div>
  );
}
