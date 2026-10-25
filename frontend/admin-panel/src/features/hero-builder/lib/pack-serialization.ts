import {
  createDefaultProject,
  isSlideFilled,
  normalizeHeroProject,
} from "@/entities/hero";
import type { HeroDesignProject, HeroSlideDraft, PublishedHeroPack } from "@/entities/hero";

/** Hydrate the editor project from a server draft pack (round-trip safe with toPublishedPack). */
export function projectFromPublishedPack(pack: PublishedHeroPack): HeroDesignProject {
  const slides: HeroSlideDraft[] = (pack.slides ?? []).map((s) => ({
    id: s.id,
    name: s.name,
    sortOrder: s.sortOrder,
    isActive: s.isActive,
    isPlaceholder: false,
    mobilePreset: s.mobilePreset,
    config: structuredClone(s.config),
  }));

  return normalizeHeroProject({
    ...createDefaultProject(),
    version: 1,
    slides,
    categoryDock: pack.categoryDock,
    mobilePreset: pack.mobilePreset ?? "balanced",
    activeSlideId: slides.find((s) => isSlideFilled(s))?.id ?? slides[0]?.id ?? "",
  });
}
