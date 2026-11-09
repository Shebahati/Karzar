import type { HeroDesignReadSource } from "@/features/home/hero-design-source";

export const heroDesignKeys = {
  pack: (source: HeroDesignReadSource, revisionId?: string) =>
    ["hero-design-pack", source, revisionId ?? "none"] as const,
};
