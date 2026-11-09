/** Storefront hero pack source selection (SSR + client must agree). */

export type HeroDesignReadSource = "static" | "api";

export const HERO_STOREFRONT_BFF_PATH = "/api/storefront/hero-design";

/** Server runtime: `HERO_STOREFRONT_API_READ=1` enables published API reads (default off). */
export function resolveHeroDesignReadSource(): HeroDesignReadSource {
  return process.env.HERO_STOREFRONT_API_READ === "1" ? "api" : "static";
}

export type HeroDesignReadMeta = {
  source: HeroDesignReadSource;
  etag?: string;
  revisionId?: string;
  packSha256?: string;
};

export type HeroDesignClientPayload = {
  source: HeroDesignReadSource;
  etag?: string;
  revisionId?: string;
  packSha256?: string;
  pack: import("@/types/hero-design").DesignedHeroPack | null;
  notModified?: boolean;
};
