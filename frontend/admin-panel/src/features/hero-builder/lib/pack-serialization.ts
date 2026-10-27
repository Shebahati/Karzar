import { normalizeHeroSlides } from "@/entities/hero";
import type { HeroDesignProject, HeroSlideDraft, PublishedHeroPack } from "@/entities/hero";

/** Editor hydration: preserve server pack dock/metadata; only normalize slide slot shape. */
export function hydrateProjectFromServerPack(pack: PublishedHeroPack): HeroDesignProject {
  const slides: HeroSlideDraft[] = (pack.slides ?? []).map((s) => ({
    id: s.id,
    name: s.name,
    sortOrder: s.sortOrder,
    isActive: s.isActive,
    isPlaceholder: false,
    mobilePreset: s.mobilePreset,
    config: structuredClone(s.config),
  }));

  const normalizedSlides = normalizeHeroSlides(slides, pack.mobilePreset ?? "balanced");
  const active =
    normalizedSlides.find((s) => !s.isPlaceholder && s.isActive)?.id ?? normalizedSlides[0]?.id ?? "";

  return {
    version: 1,
    activeSlideId: active,
    slides: normalizedSlides,
    categoryDock: structuredClone(pack.categoryDock),
    showGrid: false,
    snapToGrid: true,
    gridSize: 4,
    previewDevice: "desktop",
    mobilePreset: pack.mobilePreset ?? "balanced",
  };
}

/** Lossless draft export: keep baseline metadata (publishedAt, dock extras) unless editor changed a field. */
export function serializeServerDraftPack(
  project: HeroDesignProject,
  baseline: PublishedHeroPack,
): PublishedHeroPack {
  const slidesById = new Map(
    project.slides.filter((s) => !s.isPlaceholder).map((s) => [s.id, s]),
  );

  const slides = (baseline.slides ?? []).map((baseSlide) => {
    const edited = slidesById.get(baseSlide.id);
    if (!edited) {
      return structuredClone(baseSlide);
    }
    return {
      ...structuredClone(baseSlide),
      name: edited.name,
      sortOrder: edited.sortOrder,
      isActive: edited.isActive,
      mobilePreset: edited.mobilePreset ?? baseSlide.mobilePreset,
      config: structuredClone(edited.config),
    };
  });

  const dockByKey = new Map((project.categoryDock?.categories ?? []).map((c) => [c.key, c]));
  const categories = (baseline.categoryDock?.categories ?? []).map((baseCat) => {
    const edited = dockByKey.get(baseCat.key);
    if (!edited) {
      return structuredClone(baseCat);
    }
    return {
      ...structuredClone(baseCat),
      ...structuredClone(edited),
      key: baseCat.key,
    };
  });

  return {
    ...structuredClone(baseline),
    version: baseline.version ?? 1,
    publishedAt: baseline.publishedAt,
    mobilePreset: project.mobilePreset ?? baseline.mobilePreset ?? "balanced",
    categoryDock: { categories },
    slides,
  };
}

export function stablePackJson(pack: PublishedHeroPack): string {
  return JSON.stringify(pack);
}

/** @deprecated use hydrateProjectFromServerPack */
export function projectFromPublishedPack(pack: PublishedHeroPack): HeroDesignProject {
  return hydrateProjectFromServerPack(pack);
}
