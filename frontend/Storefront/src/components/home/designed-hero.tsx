"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { flushSync } from "react-dom";
import Link from "next/link";
import {
  AnimatePresence,
  animate,
  motion,
  useMotionValue,
  type PanInfo,
} from "framer-motion";
import { ChevronLeft, ChevronRight } from "react-iconly";
import { HeroCategoryOrbs } from "@/components/home/hero-category-orbs";
import {
  HERO_DRAG_SETTLE,
  HERO_SHEET_EASE,
  HERO_SHEET_MS,
  HERO_SHEET_MS_MOBILE,
  HERO_SHEET_MS_REDUCED,
  HERO_SHEET_UNDERLAY,
  HERO_SWIPE_CONFIDENCE,
  HERO_SWIPE_OFFSET,
  heroSheetDesktopVariants,
  heroSheetReducedVariants,
  HERO_DESKTOP_MS,
  heroSheetTransition,
  heroSheetVariants,
  heroSwipePower,
} from "@/components/home/hero-sheet-motion";
import {
  featuredOrbs,
  HERO_ORB_CATEGORIES,
  orbsFromPublishedDock,
  orbsFromRoots,
} from "@/config/hero-orbs";
import { CampaignHeroGeometrySizer } from "@/components/home/campaign-hero-geometry-sizer";
import { CampaignHeroSlide } from "@/components/home/campaign-hero-slide";
import { resolveCampaignHeroCtas } from "@/lib/hero-campaign-cta";
import { HeroBackgroundImage } from "@/lib/hero-background-image";
import {
  CAMPAIGN_COMPACT_MAX_PX,
  isRebornFiveCampaign,
} from "@/lib/hero-campaign-layout";
import { composeHeroForMobile, type MobileComposePreset } from "@/lib/mobile-hero-compose";
import { cn } from "@/lib/utils";
import type { CategoryTreeNode } from "@/types/category";
import type { DesignedHeroConfig, DesignedHeroPack, DesignedHeroSlide } from "@/types/hero-design";

const AUTOPLAY_MS = 7000;
/** Hard cap — approved campaign is five slides / five featured dock orbs. */
const MAX_ACTIVE_SLIDES = 5;

function HeroAutoplayIcon({ paused }: { paused: boolean }) {
  if (paused) {
    return (
      <svg aria-hidden width={18} height={18} viewBox="0 0 24 24" fill="currentColor">
        <path d="M8 5.5v13a1 1 0 0 0 1.52.86l10.5-6.5a1 1 0 0 0 0-1.72l-10.5-6.5A1 1 0 0 0 8 5.5Z" />
      </svg>
    );
  }
  return (
    <svg aria-hidden width={18} height={18} viewBox="0 0 24 24" fill="currentColor">
      <path d="M7 5.5h3v13H7zm7 0h3v13h-3z" />
    </svg>
  );
}

function overlayCss(config: DesignedHeroConfig): string {
  const o = config.overlay;
  if (o.mode === "solid") return o.solidColor;
  return `linear-gradient(${o.gradientAngle}deg, ${o.gradientFrom}, ${o.gradientTo})`;
}

function Layer({
  x,
  y,
  className,
  style,
  children,
}: {
  x: number;
  y: number;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  // x is % inset-inline-start (RTL → physical right). Prefer small x + typography.align
  // "start" so Persian copy hugs the right; large x + "end" wrongly parks copy on the left.
  return (
    <div className={cn("absolute z-20", className)} style={{ insetInlineStart: `${x}%`, top: `${y}%`, ...style }}>
      {children}
    </div>
  );
}

function BadgeLive({
  badge,
  lite,
}: {
  badge: DesignedHeroConfig["badges"][number];
  lite?: boolean;
}) {
  const base = "max-w-[220px] shadow-elevated";
  if (badge.style === "chip") {
    return (
      <div
        className={cn(
          base,
          "rounded-full border border-white/25 bg-white/15 px-3 py-1.5 text-white",
          !lite && "backdrop-blur-md",
        )}
      >
        <span className="text-xs font-bold">{badge.label}</span>
      </div>
    );
  }
  return (
    <div
      className={cn(base, "rounded-full px-3 py-1.5 text-white")}
      style={{ background: "linear-gradient(135deg,#D02327,#a41a1f)" }}
    >
      <span className="text-xs font-bold">{badge.label}</span>
    </div>
  );
}

function SlideCanvas({
  slide,
  reducedMotion,
  blurred,
  mobilePreset,
  isMobile,
  priority,
  primaryHeading = false,
  useCampaignLayout,
  campaignCompact,
  contentVisible = true,
  onImageReadyChange,
  campaignStageFill,
}: {
  slide: DesignedHeroSlide;
  reducedMotion: boolean;
  blurred?: boolean;
  mobilePreset?: MobileComposePreset | null;
  isMobile?: boolean;
  priority?: boolean;
  primaryHeading?: boolean;
  useCampaignLayout?: boolean;
  campaignCompact?: boolean;
  contentVisible?: boolean;
  onImageReadyChange?: (ready: boolean) => void;
  /** Fill shared strip stage height (compact campaign mobile strip). */
  campaignStageFill?: boolean;
}) {
  if (useCampaignLayout) {
    return (
      <CampaignHeroSlide
        slide={slide}
        compact={Boolean(campaignCompact)}
        priority={priority}
        primaryHeading={primaryHeading}
        contentVisible={contentVisible}
        onImageReadyChange={onImageReadyChange}
        stageFill={campaignStageFill}
        className={cn(blurred && "scale-[1.015] opacity-40 transition duration-300")}
      />
    );
  }

  const composed =
    isMobile && mobilePreset ? composeHeroForMobile(slide.config, mobilePreset) : null;
  const config = composed?.config ?? slide.config;
  const overlayOpacity = composed?.overlayOpacity ?? config.overlay.opacity;
  // Mobile + reduced-motion: no CSS keyframe layer (esp. infinite float).
  const lite = Boolean(isMobile || reducedMotion);
  const anim =
    lite || config.animation === "none" || blurred ? "" : `hero-anim-${config.animation}`;

  const bgSrc =
    config.background.mode === "image"
      ? config.background.imageUrl || "/images/hero/karzar-metrology-lab.jpg"
      : null;

  return (
    <div
      className={cn(
        "absolute inset-0",
        // Desktop only: opacity/transform transition for menu blur. Mobile strip
        // drag is GPU x-transform — CSS transform transitions fight the finger.
        !lite && "transition-[opacity,transform] duration-300 ease-out will-change-transform",
        blurred && "scale-[1.015] opacity-40",
      )}
      style={{ backgroundColor: HERO_SHEET_UNDERLAY }}
      data-mobile-preset={isMobile ? mobilePreset ?? undefined : undefined}
    >
      {config.background.mode === "color" || !bgSrc ? (
        <div className="absolute inset-0" style={{ background: config.background.color }} />
      ) : (
        <HeroBackgroundImage
          desktopSrc={bgSrc}
          mobileSrc={config.background.mobileImageUrl}
          focal={config.background.focal || "center"}
          priority={priority}
          sizes={isMobile ? "100vw" : "(max-width: 1024px) 100vw, 100vw"}
          className="object-cover"
          fallback={
            <div className="absolute inset-0" style={{ backgroundColor: HERO_SHEET_UNDERLAY }} />
          }
        />
      )}

      <div
        className="absolute inset-0"
        style={{ background: overlayCss(config), opacity: overlayOpacity }}
      />

      <div className={cn("absolute inset-0", anim, blurred && "opacity-40")}>
        <Layer
          x={config.typography.position.x}
          y={config.typography.position.y}
          style={{
            width: config.typography.maxWidth,
            maxWidth: "92%",
            textAlign:
              config.typography.align === "start"
                ? "right"
                : config.typography.align === "end"
                  ? "left"
                  : "center",
          }}
        >
          {primaryHeading ? (
            <h1
              className="font-extrabold leading-[1.18] tracking-tight"
              style={{
                color: config.typography.titleColor,
                fontSize: `clamp(1.5rem, 4vw, ${config.typography.titleSize}px)`,
                textShadow: "0 2px 20px rgba(0,0,0,0.45)",
              }}
            >
              {config.typography.title}
            </h1>
          ) : (
            <h2
              className="font-extrabold leading-[1.18] tracking-tight"
              style={{
                color: config.typography.titleColor,
                fontSize: `clamp(1.5rem, 4vw, ${config.typography.titleSize}px)`,
                textShadow: "0 2px 20px rgba(0,0,0,0.45)",
              }}
            >
              {config.typography.title}
            </h2>
          )}
          <div
            className={cn(
              "mt-3 h-px w-10",
              // start→right (RTL): keep accent under the right edge of the copy block
              config.typography.align === "start" && "me-auto",
              config.typography.align === "end" && "ms-auto",
              config.typography.align === "center" && "mx-auto",
            )}
            style={{ background: "rgba(208,35,39,0.85)" }}
            aria-hidden
          />
          <p
            className="mt-4 max-w-prose font-normal leading-relaxed"
            style={{
              color: config.typography.subtitleColor,
              fontSize: `clamp(0.9rem, 1.55vw, ${config.typography.subtitleSize}px)`,
              textShadow: "0 1px 12px rgba(0,0,0,0.4)",
            }}
          >
            {config.typography.subtitle}
          </p>
        </Layer>

        {config.buttons.map((button, i) => {
          const preset =
            button.stylePreset ?? (button.variant === "glass" ? "on-dark-glass" : "primary");
          const size = button.sizePreset ?? "md";
          const pad =
            size === "sm"
              ? "px-3.5 py-2 text-xs"
              : size === "lg"
                ? "px-5 py-3 text-sm sm:text-base"
                : size === "pill"
                  ? "rounded-full px-5 py-2.5 text-sm"
                  : "px-4 py-2.5 text-sm";
          const visual: CSSProperties =
            preset === "soft"
              ? { background: "#5E5F5E", color: "#fff" }
              : preset === "on-dark-glass"
                ? {
                    background: lite ? "rgba(255,255,255,0.22)" : "rgba(255,255,255,0.14)",
                    color: "#fff",
                    ...(lite ? {} : { backdropFilter: "blur(12px)" }),
                  }
                : preset === "on-dark-outline"
                  ? {
                      background: "transparent",
                      color: "#fff",
                      border: "1.5px solid rgba(255,255,255,0.55)",
                    }
                  : { background: "#D02327", color: "#fff" };
          const href = button.action.type === "href" ? button.action.value : "/catalog";
          return (
            <Layer
              key={button.id}
              x={button.position.x}
              y={button.position.y}
              className={cn(
                !lite && config.animation === "stagger-up" && `hero-stagger-${Math.min(i + 2, 4)}`,
              )}
            >
              <Link
                href={href}
                className={cn(
                  "inline-block text-center font-semibold whitespace-nowrap transition hover:opacity-95 active:scale-[0.98]",
                  // Match typography: start maps to physical right in designed-hero Layer
                  config.typography.align === "start" && "text-right",
                  config.typography.align === "end" && "text-left",
                  pad,
                  size !== "pill" && "rounded-xl",
                )}
                style={visual}
              >
                {button.label}
              </Link>
            </Layer>
          );
        })}

        {config.badges.map((badge) => (
          <Layer key={badge.id} x={badge.position.x} y={badge.position.y}>
            <BadgeLive badge={badge} lite={lite} />
          </Layer>
        ))}

        {/* Nested product preview rail is desktop-only — heavy DOM on phones. */}
        {!isMobile && config.carousel?.enabled ? (
          <Layer
            x={config.carousel.position.x}
            y={config.carousel.position.y}
            className={cn(
              "w-[min(360px,72vw)]",
              config.carousel.layoutPreset === "row-large" && "w-[min(440px,82vw)]",
              config.carousel.layoutPreset === "row-compact" && "w-[min(280px,68vw)]",
              config.carousel.layoutPreset === "stack" && "w-[min(220px,60vw)]",
            )}
          >
            <div
              className={cn(
                "rounded-2xl p-3 shadow-[0_12px_36px_rgba(0,0,0,0.28)]",
                (config.carousel.stylePreset ?? "rail-soft") === "cards-elevated" &&
                  "bg-white text-ink",
                (config.carousel.stylePreset ?? "rail-soft") === "rail-soft" &&
                  "bg-white/14 text-white",
                (config.carousel.stylePreset ?? "rail-soft") === "strip-minimal" &&
                  "bg-transparent text-white",
                (config.carousel.stylePreset ?? "rail-soft") === "spotlight" &&
                  "bg-white/16 text-white",
              )}
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="text-xs font-bold sm:text-sm">
                  {config.carousel.categoryLabel || "محصولات"}
                </span>
                <Link
                  href={
                    config.carousel.categorySlug
                      ? `/categories/${config.carousel.categorySlug}`
                      : "/catalog"
                  }
                  className="rounded-full bg-primary px-2.5 py-0.5 text-[10px] font-bold text-white"
                >
                  بیشتر
                </Link>
              </div>
              <div
                className={cn(
                  "flex gap-2 pb-1",
                  config.carousel.layoutPreset === "stack"
                    ? "flex-col"
                    : "h-scroll",
                )}
              >
                {(config.carousel.previewTitles?.length
                  ? config.carousel.previewTitles
                  : Array.from({ length: config.carousel.maxItems }, (_, i) => `محصول ${i + 1}`)
                )
                  .slice(0, config.carousel.maxItems)
                  .map((title, ti) => (
                    <Link
                      key={`${title}-${ti}`}
                      href="/catalog"
                      className={cn(
                        "min-w-[96px] shrink-0 rounded-xl p-2 transition hover:opacity-90",
                        (config.carousel.stylePreset ?? "rail-soft") === "cards-elevated"
                          ? "bg-[#F3F3F3] text-ink"
                          : "bg-white/[0.92] text-ink",
                        (config.carousel.stylePreset ?? "rail-soft") === "spotlight" &&
                          ti === 0 &&
                          "min-w-[124px]",
                      )}
                    >
                      <div className="mb-2 aspect-[4/3] rounded-lg bg-[#E8E8E8]" />
                      <div className="line-clamp-2 text-[10px] font-bold leading-snug">{title}</div>
                    </Link>
                  ))}
              </div>
            </div>
          </Layer>
        ) : null}
      </div>
    </div>
  );
}

/**
 * Sheet strip: next | current | prev (RTL page-turn), drag follows pointer, then settle.
 * Next = content moves right (ورق از چپ به راست).
 * Mobile-only; desktop uses AnimatePresence sheet (arrows + autoplay, no drag).
 *
 * Android smoothness: 1:1 x tracking (±width) + direction lock.
 * Do NOT setState on drag start — that re-renders 3 SlideCanvases mid-gesture.
 * Do NOT setState / flip touch-action on drag end before settle owns `x` —
 * Framer starts post-drag inertia before onDragEnd (postRender); killing that
 * and continuing animate from the live motion value avoids the finger-lift hitch.
 */
function HeroSheetStrip({
  slides,
  index,
  menuOpen,
  packPreset,
  isMobile,
  nudge,
  onNudgeHandled,
  onCommitNext,
  onCommitPrev,
  useCampaignLayout,
}: {
  slides: DesignedHeroSlide[];
  index: number;
  menuOpen: boolean;
  packPreset: MobileComposePreset;
  isMobile: boolean;
  nudge: "next" | "prev" | null;
  onNudgeHandled: () => void;
  onCommitNext: () => void;
  onCommitPrev: () => void;
  useCampaignLayout?: boolean;
}) {
  const count = slides.length;
  const containerRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const widthRef = useRef(0);
  const settlingRef = useRef(false);
  const [width, setWidth] = useState(0);
  /** Disables drag after settle has started (deferred); also re-triggers nudge effect. */
  const [locked, setLocked] = useState(false);
  const x = useMotionValue(0);

  const current = slides[index]!;
  const prev = slides[(index - 1 + count) % count]!;
  const next = slides[(index + 1) % count]!;
  const currentPreset = (current.mobilePreset ?? packPreset) as MobileComposePreset;
  const prevPreset = (prev.mobilePreset ?? packPreset) as MobileComposePreset;
  const nextPreset = (next.mobilePreset ?? packPreset) as MobileComposePreset;
  const settleMs = isMobile ? HERO_SHEET_MS_MOBILE : HERO_SHEET_MS;

  const restoreTrackInteraction = useCallback(() => {
    const track = trackRef.current;
    if (!track) return;
    track.style.touchAction = "pan-y";
    track.style.pointerEvents = "";
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const measure = () => {
      const w = el.clientWidth;
      widthRef.current = w;
      setWidth(w);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const settleTo = useCallback(
    (target: number, commit: () => void) => {
      const w = widthRef.current;
      if (!w) {
        flushSync(() => {
          commit();
        });
        x.set(0);
        settlingRef.current = false;
        setLocked(false);
        restoreTrackInteraction();
        return;
      }
      settlingRef.current = true;
      // Block further input without a React re-render on this frame.
      const track = trackRef.current;
      if (track) track.style.pointerEvents = "none";
      // Framer's drag `stop()` already started inertia on `x` before onDragEnd.
      x.stop();
      animate(x, target, {
        duration: settleMs,
        ease: HERO_SHEET_EASE,
        onComplete: () => {
          // Settle completes first; then atomic React commit; then strip x reset.
          flushSync(() => {
            commit();
          });
          x.set(0);
          settlingRef.current = false;
          setLocked(false);
          restoreTrackInteraction();
        },
      });
      // Defer drag=false until after settle owns the motion value — synchronous
      // setLocked here re-renders the strip and hitch-snaps on Android Chrome.
      requestAnimationFrame(() => {
        if (settlingRef.current) setLocked(true);
      });
    },
    [x, settleMs, restoreTrackInteraction],
  );

  useEffect(() => {
    if (!nudge || locked || settlingRef.current) return;
    const w = widthRef.current;
    // RTL next: drag/nudge content to the right (reveals next parked on the left).
    if (nudge === "next") {
      settleTo(w || 1, () => {
        onCommitNext();
        onNudgeHandled();
      });
    } else {
      settleTo(-(w || 1), () => {
        onCommitPrev();
        onNudgeHandled();
      });
    }
  }, [nudge, locked, settleTo, onCommitNext, onCommitPrev, onNudgeHandled]);

  const settleBack = useCallback(() => {
    const track = trackRef.current;
    if (track) track.style.pointerEvents = "none";
    x.stop();
    animate(x, 0, {
      ...HERO_DRAG_SETTLE,
      onComplete: restoreTrackInteraction,
    });
  }, [x, restoreTrackInteraction]);

  const onDragEnd = useCallback(
    (_: MouseEvent | TouchEvent | PointerEvent, info: PanInfo) => {
      if (settlingRef.current) return;
      // Do not restore touch-action here — flipping pan-y on the release frame
      // causes an Android compositor hitch; restore after settle completes.
      if (menuOpen || locked || count <= 1) {
        settleBack();
        return;
      }
      const w = widthRef.current || 1;
      const { offset, velocity } = info;
      const power = heroSwipePower(offset.x, velocity.x);
      // Drag right → next; drag left → prev (RTL page-turn).
      if (offset.x > HERO_SWIPE_OFFSET || power > HERO_SWIPE_CONFIDENCE) {
        settleTo(w, onCommitNext);
      } else if (offset.x < -HERO_SWIPE_OFFSET || power < -HERO_SWIPE_CONFIDENCE) {
        settleTo(-w, onCommitPrev);
      } else {
        settleBack();
      }
    },
    [
      menuOpen,
      locked,
      count,
      settleBack,
      settleTo,
      onCommitNext,
      onCommitPrev,
    ],
  );

  const stripShellClass = useCampaignLayout
    ? "relative grid w-full grid-cols-1 grid-rows-1 overflow-hidden"
    : "absolute inset-0 overflow-hidden";
  const trackClass = useCampaignLayout
    ? "relative col-start-1 row-start-1 h-full min-h-0 w-full cursor-grab active:cursor-grabbing overflow-hidden"
    : "absolute inset-0 cursor-grab active:cursor-grabbing";

  return (
    <div
      ref={containerRef}
      className={stripShellClass}
      style={{ backgroundColor: HERO_SHEET_UNDERLAY }}
    >
      {useCampaignLayout ? (
        slides.map((s) => (
          <div
            key={`campaign-strip-sizer-${s.id}`}
            className="invisible col-start-1 row-start-1 w-full select-none pointer-events-none"
            aria-hidden
          >
            <CampaignHeroGeometrySizer slide={s} />
          </div>
        ))
      ) : null}
      <motion.div
        ref={trackRef}
        className={trackClass}
        style={{
          x,
          willChange: "transform",
          touchAction: "pan-y",
          backgroundColor: HERO_SHEET_UNDERLAY,
        }}
        drag={menuOpen || locked || width <= 0 ? false : "x"}
        dragDirectionLock
        dragConstraints={
          width > 0 ? { left: -width, right: width } : { left: 0, right: 0 }
        }
        // Zero elastic: any overshoot makes Framer's pre-onDragEnd inertia
        // spring back toward the constraint for a frame (finger-lift hitch).
        dragElastic={0}
        dragMomentum={false}
        onDirectionLock={(axis) => {
          // Once horizontal intent is clear, stop Android Chrome from claiming
          // the gesture for vertical scroll (reads as jump / hitch).
          const track = trackRef.current;
          if (track) track.style.touchAction = axis === "x" ? "none" : "pan-y";
        }}
        onDragEnd={onDragEnd}
      >
        {width > 0 ? (
          <>
            <div
              className="absolute inset-0"
              style={{ transform: `translate3d(${-width}px,0,0)` }}
              aria-hidden
            >
              <SlideCanvas
                slide={next}
                reducedMotion={isMobile}
                blurred={menuOpen}
                mobilePreset={nextPreset}
                isMobile={isMobile}
                useCampaignLayout={useCampaignLayout}
                campaignCompact={useCampaignLayout}
                campaignStageFill={useCampaignLayout}
                contentVisible={false}
              />
            </div>
            <div
              className={
                useCampaignLayout ? "absolute inset-0 z-[1]" : "absolute inset-0"
              }
              data-testid="campaign-hero-strip-active"
            >
              <SlideCanvas
                slide={current}
                reducedMotion={isMobile}
                blurred={menuOpen}
                mobilePreset={currentPreset}
                isMobile={isMobile}
                priority={index === 0}
                primaryHeading={index === 0}
                useCampaignLayout={useCampaignLayout}
                campaignCompact={useCampaignLayout}
                campaignStageFill={useCampaignLayout}
              />
            </div>
            <div
              className="absolute inset-0"
              style={{ transform: `translate3d(${width}px,0,0)` }}
              aria-hidden
            >
              <SlideCanvas
                slide={prev}
                reducedMotion={isMobile}
                blurred={menuOpen}
                mobilePreset={prevPreset}
                isMobile={isMobile}
                useCampaignLayout={useCampaignLayout}
                campaignCompact={useCampaignLayout}
                campaignStageFill={useCampaignLayout}
                contentVisible={false}
              />
            </div>
          </>
        ) : useCampaignLayout ? null : (
          <SlideCanvas
            slide={current}
            reducedMotion={isMobile}
            blurred={menuOpen}
            mobilePreset={currentPreset}
            isMobile={isMobile}
            priority={index === 0}
            primaryHeading={index === 0}
            useCampaignLayout={useCampaignLayout}
            campaignCompact={useCampaignLayout}
          />
        )}
      </motion.div>
    </div>
  );
}

export function DesignedHero({
  pack,
  roots = [],
  menuOpen: menuOpenProp,
  onMenuOpenChange,
}: {
  pack: DesignedHeroPack;
  roots?: CategoryTreeNode[];
  menuOpen?: boolean;
  onMenuOpenChange?: (open: boolean) => void;
}) {
  const slides = useMemo(() => {
    const seen = new Set<string>();
    return [...pack.slides]
      .filter((s) => s.isActive)
      .sort((a, b) => a.sortOrder - b.sortOrder)
      .filter((s) => {
        if (seen.has(s.id)) return false;
        seen.add(s.id);
        return true;
      })
      .slice(0, MAX_ACTIVE_SLIDES)
      .map((slide) => resolveCampaignHeroCtas(slide, roots));
  }, [pack.slides, roots]);

  const publishedDockCategories = pack.categoryDock?.categories;
  const hasPublishedDock = Boolean(publishedDockCategories?.length);

  const orbDefs = useMemo(() => {
    // Admin-published dock is authoritative for membership + featuredOrder 0–4.
    if (publishedDockCategories?.length) {
      return orbsFromPublishedDock(publishedDockCategories, roots);
    }
    const live = orbsFromRoots(roots, null);
    if (live.length) return live;
    return HERO_ORB_CATEGORIES;
  }, [roots, publishedDockCategories]);

  const campaignMode = useMemo(() => isRebornFiveCampaign(slides), [slides]);

  const [index, setIndex] = useState(0);
  const [direction, setDirection] = useState(1);
  const [userPaused, setUserPaused] = useState(false);
  const [hoverPaused, setHoverPaused] = useState(false);
  const [focusPaused, setFocusPaused] = useState(false);
  const [visibilityPaused, setVisibilityPaused] = useState(false);
  const [internalMenu, setInternalMenu] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [isCompactLayout, setIsCompactLayout] = useState(false);
  const [sheetNudge, setSheetNudge] = useState<"next" | "prev" | null>(null);
  const [campaignPending, setCampaignPending] = useState<{
    index: number;
    gen: number;
  } | null>(null);
  const campaignPendingGenRef = useRef(0);
  const campaignPendingRef = useRef(campaignPending);
  const [autoplayEpoch, setAutoplayEpoch] = useState(0);
  /** Fine-pointer split: visual left/right half of hero shows only that arrow. */
  const [arrowSide, setArrowSide] = useState<"left" | "right" | null>(null);
  const regionRef = useRef<HTMLElement>(null);

  const menuOpen = menuOpenProp ?? internalMenu;
  const setMenuOpen = onMenuOpenChange ?? setInternalMenu;

  useEffect(() => {
    campaignPendingRef.current = campaignPending;
  }, [campaignPending]);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    const mobileMq = window.matchMedia("(max-width: 767px)");
    const compactMq = window.matchMedia(`(max-width: ${CAMPAIGN_COMPACT_MAX_PX}px)`);
    const update = () => {
      setIsMobile(mobileMq.matches);
      setIsCompactLayout(campaignMode ? compactMq.matches : mobileMq.matches);
    };
    update();
    mobileMq.addEventListener("change", update);
    compactMq.addEventListener("change", update);
    return () => {
      mobileMq.removeEventListener("change", update);
      compactMq.removeEventListener("change", update);
    };
  }, [campaignMode]);

  const slideCount = slides.length;
  const activeIndex = slideCount
    ? ((index % slideCount) + slideCount) % slideCount
    : 0;
  const slide = slides[activeIndex];

  // Clamp when pack shrinks (e.g. 13 → 6) so we never sit past the last slide.
  useEffect(() => {
    if (!slideCount) return;
    setIndex((i) => ((i % slideCount) + slideCount) % slideCount);
  }, [slideCount]);

  const mobilePreset = (
    slide?.mobilePreset ??
    pack.mobilePreset ??
    "balanced"
  ) as MobileComposePreset;

  const packMobilePreset = (pack.mobilePreset ?? "balanced") as MobileComposePreset;

  const bumpAutoplayEpoch = useCallback(() => {
    setAutoplayEpoch((e) => e + 1);
  }, []);

  const queueCampaignTransition = useCallback(
    (next: number) => {
      campaignPendingGenRef.current += 1;
      setCampaignPending({ index: next, gen: campaignPendingGenRef.current });
    },
    [],
  );

  const onCampaignPendingReady = useCallback(
    (ready: boolean, gen: number, targetIndex: number) => {
      if (!ready) return;
      const pending = campaignPendingRef.current;
      if (!pending || pending.gen !== gen) return;
      setCampaignPending(null);
      setIndex(targetIndex);
    },
    [],
  );

  const commitNext = useCallback(() => {
    if (!slideCount) return;
    setDirection(1);
    const next = (index + 1) % slideCount;
    if (campaignMode) {
      // Compact (mobile/tablet strip + reduced-motion): sync index; desktop full-bleed keeps preload gate.
      if (isCompactLayout) {
        setCampaignPending(null);
        setIndex(next);
        return;
      }
      queueCampaignTransition(next);
      return;
    }
    setIndex(next);
  }, [slideCount, campaignMode, isCompactLayout, index, queueCampaignTransition]);

  const commitPrev = useCallback(() => {
    if (!slideCount) return;
    setDirection(-1);
    const next = (index - 1 + slideCount) % slideCount;
    if (campaignMode) {
      if (isCompactLayout) {
        setCampaignPending(null);
        setIndex(next);
        return;
      }
      queueCampaignTransition(next);
      return;
    }
    setIndex(next);
  }, [slideCount, campaignMode, isCompactLayout, index, queueCampaignTransition]);

  /** Mobile sheet strip: index must update in the same flushSync as x→0 (no campaign pending). */
  const commitNextStrip = useCallback(() => {
    if (!slideCount) return;
    setDirection(1);
    setCampaignPending(null);
    setIndex((index + 1) % slideCount);
  }, [slideCount, index]);

  const commitPrevStrip = useCallback(() => {
    if (!slideCount) return;
    setDirection(-1);
    setCampaignPending(null);
    setIndex((index - 1 + slideCount) % slideCount);
  }, [slideCount, index]);

  const goNext = useCallback(() => {
    if (!slideCount) return;
    bumpAutoplayEpoch();
    // Mobile strip: nudge-driven settle; desktop AnimatePresence: commit index.
    if (isMobile && !reducedMotion) {
      setSheetNudge((n) => n ?? "next");
      return;
    }
    commitNext();
  }, [slideCount, isMobile, reducedMotion, commitNext, bumpAutoplayEpoch]);

  const goPrev = useCallback(() => {
    if (!slideCount) return;
    bumpAutoplayEpoch();
    if (isMobile && !reducedMotion) {
      setSheetNudge((n) => n ?? "prev");
      return;
    }
    commitPrev();
  }, [slideCount, isMobile, reducedMotion, commitPrev, bumpAutoplayEpoch]);

  const autoplayBlocked =
    userPaused || hoverPaused || focusPaused || visibilityPaused || menuOpen;

  const toggleAutoplay = useCallback(() => {
    setUserPaused((wasPaused) => {
      if (wasPaused) {
        setHoverPaused(false);
        setFocusPaused(false);
        return false;
      }
      return true;
    });
  }, []);

  // Desktop-only autoplay — mobile stays swipe/manual (saves timers + slide churn).
  useEffect(() => {
    if (isMobile || slideCount <= 1 || autoplayBlocked || reducedMotion) return;
    const t = window.setInterval(() => {
      commitNext();
    }, AUTOPLAY_MS);
    return () => window.clearInterval(t);
  }, [isMobile, slideCount, autoplayBlocked, reducedMotion, commitNext, autoplayEpoch]);

  useEffect(() => {
    const updateVisibility = () => setVisibilityPaused(document.hidden);
    updateVisibility();
    document.addEventListener("visibilitychange", updateVisibility);
    return () => document.removeEventListener("visibilitychange", updateVisibility);
  }, []);

  useEffect(() => {
    const el = regionRef.current;
    if (!el) return;
    const onKey = (e: KeyboardEvent) => {
      if (menuOpen) {
        if (e.key === "Escape") {
          e.preventDefault();
          setMenuOpen(false);
        }
        return;
      }
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.isContentEditable ||
          target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT")
      ) {
        return;
      }
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        goNext();
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        goPrev();
      } else if (e.key === " " || e.key === "Spacebar") {
        e.preventDefault();
        toggleAutoplay();
      }
    };
    el.addEventListener("keydown", onKey);
    return () => el.removeEventListener("keydown", onKey);
  }, [menuOpen, goNext, goPrev, setMenuOpen, toggleAutoplay]);

  if (!slide) return null;

  const featuredRaw = featuredOrbs(orbDefs as typeof HERO_ORB_CATEGORIES);
  // When pack ships a dock, honor featuredOrder exactly (no silent first-5 fallback).
  const featured = featuredRaw.length
    ? featuredRaw
    : hasPublishedDock
      ? []
      : (orbDefs as typeof HERO_ORB_CATEGORIES).slice(0, 5);
  /**
   * Passive highlight only — orb clicks navigate to category pages.
   * Match by stable linkedOrbKey (never slide index — that drifts vs 5 dock slots).
   * -1 = no dock highlight (e.g. 6th filler slide).
   */
  const orbActive = (() => {
    const key = slide.config.linkedOrbKey;
    if (!key || !featured.length) return -1;
    return featured.findIndex((o) => o.key === key);
  })();

  const slideArrowClass = (side: "left" | "right") =>
    cn(
      "pointer-events-auto absolute top-1/2 z-30 grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full outline-none",
      "bg-black/68 text-white shadow-[0_10px_28px_rgba(0,0,0,0.44)] ring-1 ring-primary",
      !isMobile && "backdrop-blur-md",
      "transition-[opacity,background-color,box-shadow] duration-300 ease-out",
      "hover-fine:bg-black/78 hover-fine:shadow-[0_12px_32px_rgba(0,0,0,0.5)] hover-fine:ring-primary/80",
      "active:bg-black/82",
      "focus-visible:!opacity-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
      // Touch / coarse: always slightly visible (bolder than prior wash)
      "opacity-75",
      // Fine pointer: hidden unless this visual half is hovered (or focused)
      "[@media(hover:hover)_and_(pointer:fine)]:opacity-0",
      arrowSide === side && "[@media(hover:hover)_and_(pointer:fine)]:!opacity-100",
    );

  const useDesktopDissolve = !isMobile && !reducedMotion;
  const sheetDuration = reducedMotion
    ? HERO_SHEET_MS_REDUCED
    : useDesktopDissolve
      ? HERO_DESKTOP_MS
      : HERO_SHEET_MS;
  const sheetVariants = reducedMotion
    ? heroSheetReducedVariants
    : useDesktopDissolve
      ? heroSheetDesktopVariants
      : heroSheetVariants;
  const useSheetStrip = isMobile && !reducedMotion && slideCount > 1;
  const campaignCompact = campaignMode && isCompactLayout;
  const pendingSlide =
    campaignPending !== null && slides[campaignPending.index]
      ? slides[campaignPending.index]
      : null;

  const sectionHeightClass = campaignMode
    ? campaignCompact
      ? "h-auto min-h-0"
      : "h-[100svh]"
    : "h-[62svh] md:h-[100svh]";

  return (
    <section
      ref={regionRef}
      tabIndex={0}
      aria-roledescription="carousel"
      aria-label="هیرو کارزار"
      className={cn(
        "group/hero relative w-full max-w-full overflow-x-clip outline-none",
        sectionHeightClass,
      )}
      style={{ backgroundColor: HERO_SHEET_UNDERLAY }}
      onMouseEnter={() => setHoverPaused(true)}
      onMouseLeave={() => {
        setHoverPaused(false);
        setArrowSide(null);
      }}
      onFocusCapture={() => setFocusPaused(true)}
      onBlurCapture={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          setFocusPaused(false);
        }
      }}
      onPointerMove={(e) => {
        if (e.pointerType !== "mouse" && e.pointerType !== "pen") return;
        const rect = e.currentTarget.getBoundingClientRect();
        const next = e.clientX - rect.left < rect.width / 2 ? "left" : "right";
        setArrowSide((prev) => (prev === next ? prev : next));
      }}
    >
      <div
        className={cn(
          "relative w-full overflow-hidden",
          campaignCompact ? "z-[1] h-auto" : "h-full",
        )}
        style={{ backgroundColor: HERO_SHEET_UNDERLAY }}
      >
        {useSheetStrip ? (
          <HeroSheetStrip
            slides={slides}
            index={activeIndex}
            menuOpen={menuOpen}
            packPreset={packMobilePreset}
            isMobile={isMobile}
            nudge={sheetNudge}
            onNudgeHandled={() => setSheetNudge(null)}
            onCommitNext={commitNextStrip}
            onCommitPrev={commitPrevStrip}
            useCampaignLayout={campaignMode}
          />
        ) : campaignCompact ? (
          <div
            className={cn(
              "relative w-full",
              campaignMode && "grid grid-cols-1 grid-rows-1",
            )}
          >
            {campaignMode ? (
              slides.map((s) => (
                <div
                  key={`campaign-compact-sizer-${s.id}`}
                  className="invisible col-start-1 row-start-1 w-full select-none pointer-events-none"
                  aria-hidden
                >
                  <CampaignHeroGeometrySizer slide={s} />
                </div>
              ))
            ) : (
              <div className="invisible pointer-events-none select-none" aria-hidden>
                <SlideCanvas
                  slide={slide}
                  reducedMotion={reducedMotion || isMobile}
                  blurred={menuOpen}
                  mobilePreset={mobilePreset}
                  isMobile={isMobile}
                  useCampaignLayout={campaignMode}
                  campaignCompact
                />
              </div>
            )}
            <div
              className={cn(
                "absolute inset-x-0 top-0 w-full",
                campaignMode && "col-start-1 row-start-1",
              )}
            >
              <AnimatePresence initial={false} custom={direction} mode="sync">
                <motion.div
                  key={slide.id}
                  data-testid="campaign-hero-active-slide"
                  custom={direction}
                  variants={sheetVariants}
                  initial="enter"
                  animate="center"
                  exit="exit"
                  transition={heroSheetTransition(sheetDuration, useDesktopDissolve)}
                  className="relative w-full"
                  style={{
                    willChange: reducedMotion ? undefined : "transform",
                    backgroundColor: HERO_SHEET_UNDERLAY,
                  }}
                >
                  <SlideCanvas
                    slide={slide}
                    reducedMotion={reducedMotion || isMobile}
                    blurred={menuOpen}
                    mobilePreset={mobilePreset}
                    isMobile={isMobile}
                    priority={activeIndex === 0}
                    primaryHeading={activeIndex === 0}
                    useCampaignLayout={campaignMode}
                    campaignCompact
                  />
                </motion.div>
              </AnimatePresence>
            </div>
          </div>
        ) : (
          <AnimatePresence initial={false} custom={direction} mode="sync">
            <motion.div
              key={slide.id}
              data-testid="campaign-hero-active-slide"
              custom={direction}
              variants={sheetVariants}
              initial="enter"
              animate="center"
              exit="exit"
              transition={heroSheetTransition(sheetDuration, useDesktopDissolve)}
              className="absolute inset-0"
              style={{
                willChange: reducedMotion ? undefined : "transform",
                backgroundColor: HERO_SHEET_UNDERLAY,
              }}
            >
              <SlideCanvas
                slide={slide}
                reducedMotion={reducedMotion || isMobile}
                blurred={menuOpen}
                mobilePreset={mobilePreset}
                isMobile={isMobile}
                priority={activeIndex === 0}
                primaryHeading={activeIndex === 0}
                useCampaignLayout={campaignMode}
                campaignCompact={campaignCompact}
              />
            </motion.div>
          </AnimatePresence>
        )}

        {pendingSlide && campaignPending && !useSheetStrip ? (
          <div
            className="pointer-events-none absolute inset-0 overflow-hidden opacity-0"
            aria-hidden
          >
            <SlideCanvas
              key={`campaign-pending-${campaignPending.gen}`}
              slide={pendingSlide}
              reducedMotion
              isMobile={isMobile}
              useCampaignLayout
              campaignCompact={campaignCompact}
              onImageReadyChange={(ready) => {
                onCampaignPendingReady(ready, campaignPending.gen, campaignPending.index);
              }}
            />
          </div>
        ) : null}

        {slides.length > 1 && !menuOpen ? (
          <>
            {/* Visual left → next (RTL carousel); physical left/right, not logical start/end */}
            <button
              type="button"
              aria-label="اسلاید بعدی"
              onClick={goNext}
              className={cn(slideArrowClass("left"), "left-3 sm:left-5")}
            >
              <ChevronLeft set="bold" size={36} />
            </button>
            <button
              type="button"
              aria-label="اسلاید قبلی"
              onClick={goPrev}
              className={cn(slideArrowClass("right"), "right-3 sm:right-5")}
            >
              <ChevronRight set="bold" size={36} />
            </button>
            {!isMobile && !reducedMotion && slideCount > 1 ? (
              <button
                type="button"
                onClick={toggleAutoplay}
                className={cn(
                  "pointer-events-auto absolute z-[45] grid h-11 w-11 place-items-center rounded-full",
                  "top-[calc(5.75rem+env(safe-area-inset-top,0px))] end-4",
                  "bg-black/55 text-white ring-1 ring-white/30 backdrop-blur-md",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                )}
                data-testid="hero-autoplay-control"
                aria-pressed={userPaused}
                aria-label={userPaused ? "ادامه پخش خودکار" : "توقف پخش خودکار"}
              >
                <HeroAutoplayIcon paused={userPaused} />
              </button>
            ) : null}
          </>
        ) : null}

        {!isMobile && !campaignCompact ? (
          <HeroCategoryOrbs
            activeIndex={orbActive}
            roots={roots}
            defs={orbDefs as typeof HERO_ORB_CATEGORIES}
            menuOpen={menuOpen}
            onMenuOpenChange={setMenuOpen}
            dockScale="md"
            dockFadeTall={false}
            respectFeaturedOnly={hasPublishedDock}
          />
        ) : null}
      </div>
    </section>
  );
}
