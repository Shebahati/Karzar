"use client";

import { useMemo } from "react";
import {
  HERO_SLIDE_SLOT_COUNT,
  isSlideFilled,
  useHeroBuilderStore,
} from "@/entities/hero";
import { cn } from "@/lib/utils";
import { resolveHeroPreviewMediaUrl } from "../lib/hero-preview-media-url";

const SLOT_LABELS = ["H01", "H02", "H03", "H04", "H05"] as const;

function slideThumbUrl(imageUrl?: string | null, mobileImageUrl?: string | null): string | null {
  const src = imageUrl || mobileImageUrl;
  return src ? resolveHeroPreviewMediaUrl(src) : null;
}

export function HeroSlideRail({
  draftSaveLabel,
  onOpenDock,
}: {
  draftSaveLabel?: string;
  onOpenDock: () => void;
}) {
  const { project, selectSlide } = useHeroBuilderStore();

  const slides = useMemo(
    () => [...project.slides].sort((a, b) => a.sortOrder - b.sortOrder),
    [project.slides],
  );

  return (
    <aside
      className={cn(
        "flex min-h-0 w-full shrink-0 flex-col gap-3 min-[1680px]:w-[17rem]",
      )}
      data-testid="hero-studio-slide-rail"
    >
      <div className="rounded-2xl border border-[#E8E8E8] bg-card px-3 py-3 shadow-sm">
        <p className="text-[10px] font-bold text-[#5E5F5E]">ناوبری اسلاید</p>
        <h2 className="mt-0.5 text-sm font-black text-[#1A1A1A]">پنج اسلات هیرو</h2>
        {draftSaveLabel ? (
          <p className="mt-2 text-[10px] font-bold leading-relaxed text-[#5E5F5E]">{draftSaveLabel}</p>
        ) : null}
      </div>

      <nav
        aria-label="اسلایدهای هیرو"
        className={cn(
          "flex gap-2 rounded-2xl border border-[#E8E8E8] bg-card p-2 shadow-sm",
          "max-[1679px]:snap-x max-[1679px]:flex-row max-[1679px]:overflow-x-auto",
          "min-[1680px]:min-h-0 min-[1680px]:flex-1 min-[1680px]:flex-col min-[1680px]:overflow-y-auto",
        )}
      >
        {slides.map((slide, index) => {
          const label = SLOT_LABELS[index] ?? `H0${index + 1}`;
          const selected = project.activeSlideId === slide.id;
          const filled = isSlideFilled(slide);
          const thumb = slideThumbUrl(
            slide.config.background.imageUrl,
            slide.config.background.mobileImageUrl,
          );
          return (
            <button
              key={slide.id}
              type="button"
              onClick={() => {
                if (!slide.isPlaceholder) selectSlide(slide.id);
              }}
              className={cn(
                "flex items-center gap-2 rounded-xl border px-2 py-2 text-start transition",
                "max-[1679px]:w-[min(17rem,78vw)] max-[1679px]:shrink-0 snap-start",
                "min-[1680px]:w-full",
                selected
                  ? "border-[#D02327] bg-[#D02327]/8 ring-1 ring-[#D02327]/30"
                  : "border-[#E8E8E8] bg-[#FAFAFA] hover:bg-[#F5F5F5]",
                slide.isPlaceholder && "border-dashed opacity-60",
              )}
            >
              <div
                className={cn(
                  "relative h-12 w-[4.25rem] shrink-0 overflow-hidden rounded-lg bg-[#1A1A1A]",
                  !thumb && "flex items-center justify-center",
                )}
              >
                {thumb ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={thumb}
                    alt=""
                    className="h-full w-full object-cover"
                    draggable={false}
                  />
                ) : (
                  <span className="text-[9px] font-bold text-white/50">خالی</span>
                )}
                <span className="absolute bottom-0 start-0 rounded-se-md bg-black/65 px-1 py-0.5 text-[8px] font-black text-white">
                  {label}
                </span>
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[11px] font-black text-[#1A1A1A]">
                  {slide.isPlaceholder ? "اسلات خالی" : slide.name}
                </p>
                <p className="mt-0.5 text-[9px] font-bold text-[#5E5F5E]">
                  ترتیب {slide.sortOrder}
                  {slide.config.linkedOrbKey ? ` · ${slide.config.linkedOrbKey}` : ""}
                </p>
                <span
                  className={cn(
                    "mt-1 inline-block rounded-md px-1.5 py-0.5 text-[8px] font-bold",
                    filled ? "bg-emerald-500/15 text-emerald-800" : "bg-amber-500/15 text-amber-800",
                  )}
                >
                  {filled ? "آماده" : "ناقص"}
                </span>
              </div>
            </button>
          );
        })}
      </nav>

      <button
        type="button"
        onClick={onOpenDock}
        className="rounded-xl border border-[#E8E8E8] bg-[#FAFAFA] px-3 py-2.5 text-[11px] font-bold text-[#1A1A1A] shadow-sm hover:bg-[#F0F0F0]"
      >
        مدیریت داک پاور ({HERO_SLIDE_SLOT_COUNT})
      </button>
    </aside>
  );
}
