import type { HeroDesignReadSource } from "@/features/home/hero-design-source";

/** Revision identity lives in query **data** (etag/revisionId), not the key — avoids stale R0 after R1. */
export const heroDesignKeys = {
  pack: (source: HeroDesignReadSource) => ["hero-design-pack", source] as const,
};
