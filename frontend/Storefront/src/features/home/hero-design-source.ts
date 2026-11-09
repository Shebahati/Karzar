/** Storefront hero pack source selection (SSR + client must agree). */

export type HeroDesignReadSource = "static" | "api";

export const HERO_STOREFRONT_BFF_PATH = "/api/storefront/hero-design";

/**
 * Max age for serving a verified API pack after a **transient** upstream failure
 * (timeout, 429, 5xx). Per-process only — not shared across Storefront instances.
 */
export const VERIFIED_API_HERO_CACHE_MAX_AGE_MS = 5 * 60 * 1000;

export type HeroDesignReadStatus =
  | "ok"
  | "not_modified"
  | "stale_verified_cache"
  | "unavailable"
  | "error";

/** Server runtime: `HERO_STOREFRONT_API_READ=1` enables published API reads (default off). */
export function resolveHeroDesignReadSource(): HeroDesignReadSource {
  return process.env.HERO_STOREFRONT_API_READ === "1" ? "api" : "static";
}

/** Upstream failures eligible for verified-cache reuse (never 404/4xx except 429). */
export function isTransientHeroApiFailure(status: number): boolean {
  if (status === 0) return true;
  if (status === 429) return true;
  return status >= 500 && status <= 599;
}

export function isPermanentHeroApiFailure(status: number): boolean {
  if (status === 404) return true;
  if (status >= 400 && status < 500 && status !== 429) return true;
  return false;
}

export type HeroDesignReadMeta = {
  source: HeroDesignReadSource;
  etag?: string;
  revisionId?: string;
  packSha256?: string;
  readStatus?: HeroDesignReadStatus;
  staleCache?: boolean;
  staleCacheAgeMs?: number;
  apiErrorStatus?: number;
};

export type HeroDesignClientPayload = HeroDesignReadMeta & {
  pack: import("@/types/hero-design").DesignedHeroPack | null;
  notModified?: boolean;
};
