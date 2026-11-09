import type { DesignedHeroPack } from "@/types/hero-design";
import {
  HERO_STOREFRONT_BFF_PATH,
  type HeroDesignClientPayload,
  type HeroDesignReadMeta,
  type HeroDesignReadStatus,
} from "@/features/home/hero-design-source";

/** Shared validation for published hero-design.json (server + client). */
export function parseDesignedHeroPack(raw: unknown): DesignedHeroPack | null {
  if (!raw || typeof raw !== "object") return null;
  const data = raw as DesignedHeroPack;
  if (data.version !== 1 || !Array.isArray(data.slides) || !data.slides.length) {
    return null;
  }
  return data;
}

export type FetchHeroDesignPackOptions = {
  etag?: string;
  revisionId?: string;
  /** Keep SSR/hydration data on `304 Not Modified`. */
  fallbackPack?: DesignedHeroPack | null;
  fallbackMeta?: HeroDesignReadMeta;
};

function parseReadStatus(
  raw: string | null,
  fallback?: HeroDesignReadStatus,
): HeroDesignReadStatus | undefined {
  if (!raw) return fallback;
  return raw as HeroDesignReadStatus;
}

/** Client + BFF unified read (never hits `/hero-design.json` directly). */
export async function fetchHeroDesignPack(
  options: FetchHeroDesignPackOptions = {},
): Promise<HeroDesignClientPayload> {
  const headers: HeadersInit = { Accept: "application/json" };
  if (options.etag) {
    headers["If-None-Match"] = `"${options.etag.replace(/^"|"$/g, "")}"`;
  }

  try {
    const res = await fetch(HERO_STOREFRONT_BFF_PATH, {
      cache: "no-store",
      headers,
    });

    const headerSource = res.headers.get(
      "x-hero-design-source",
    ) as HeroDesignReadMeta["source"] | null;
    const headerStatus = parseReadStatus(res.headers.get("x-hero-read-status"));
    const headerStale = res.headers.get("x-hero-stale-cache") === "1";

    if (res.status === 304) {
      const etag =
        res.headers.get("etag")?.replace(/^"|"$/g, "") ?? options.etag;
      const source =
        headerSource ?? options.fallbackMeta?.source ?? "static";
      const readStatus =
        parseReadStatus(res.headers.get("x-hero-read-status"), "not_modified") ??
        "not_modified";
      return {
        source,
        etag,
        revisionId: options.fallbackMeta?.revisionId,
        packSha256: options.fallbackMeta?.packSha256,
        pack: options.fallbackPack ?? null,
        notModified: true,
        readStatus,
        staleCache: headerStale || options.fallbackMeta?.staleCache,
      };
    }

    if (res.ok) {
      const json = (await res.json()) as HeroDesignClientPayload & {
        pack?: unknown;
      };
      const pack = parseDesignedHeroPack(json.pack);
      const source =
        json.source ?? headerSource ?? options.fallbackMeta?.source ?? "static";

      return {
        source,
        etag: json.etag ?? res.headers.get("etag")?.replace(/^"|"$/g, ""),
        revisionId: json.revisionId,
        packSha256: json.packSha256,
        pack,
        readStatus:
          json.readStatus ??
          headerStatus ??
          parseReadStatus(res.headers.get("x-hero-read-status")) ??
          (pack ? "ok" : "unavailable"),
        staleCache: json.staleCache ?? headerStale,
        staleCacheAgeMs: json.staleCacheAgeMs,
        apiErrorStatus: json.apiErrorStatus,
      };
    }

    const source = options.fallbackMeta?.source ?? headerSource ?? "static";
    const canKeepApiPack =
      source === "api" &&
      options.fallbackPack &&
      options.fallbackMeta?.staleCache === true;

    return {
      source,
      pack: canKeepApiPack ? (options.fallbackPack ?? null) : null,
      etag: options.etag,
      revisionId: options.fallbackMeta?.revisionId,
      packSha256: options.fallbackMeta?.packSha256,
      readStatus: source === "api" ? "unavailable" : options.fallbackMeta?.readStatus,
      apiErrorStatus: res.status,
      staleCache: canKeepApiPack ? options.fallbackMeta?.staleCache : false,
    };
  } catch {
    const source = options.fallbackMeta?.source ?? "static";
    const keepStale =
      source === "api" &&
      !!options.fallbackPack &&
      options.fallbackMeta?.staleCache;

    return {
      source,
      pack: keepStale ? (options.fallbackPack ?? null) : null,
      etag: options.etag,
      revisionId: options.fallbackMeta?.revisionId,
      packSha256: options.fallbackMeta?.packSha256,
      readStatus: source === "api" ? "error" : undefined,
      apiErrorStatus: 0,
      staleCache: keepStale,
    };
  }
}
