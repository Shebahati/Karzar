import type { DesignedHeroPack } from "@/types/hero-design";
import {
  HERO_STOREFRONT_BFF_PATH,
  type HeroDesignClientPayload,
  type HeroDesignReadMeta,
  type HeroDesignReadSource,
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
  /**
   * Hydration / 304 only — never used to preserve pack after BFF errors
   * (stale reuse is authorized only via BFF `stale_verified_cache` on HTTP 200).
   */
  fallbackPack?: DesignedHeroPack | null;
  fallbackMeta?: HeroDesignReadMeta;
};

function normalizeEtag(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  return value.replace(/^"|"$/g, "");
}

function parseReadStatus(
  raw: string | null,
  fallback?: HeroDesignReadStatus,
): HeroDesignReadStatus | undefined {
  if (!raw) return fallback;
  return raw as HeroDesignReadStatus;
}

function apiUnavailable(
  source: HeroDesignReadSource,
  etag: string | undefined,
  meta: HeroDesignReadMeta | undefined,
  readStatus: HeroDesignReadStatus,
  apiErrorStatus?: number,
): HeroDesignClientPayload {
  return {
    source,
    pack: null,
    etag,
    revisionId: meta?.revisionId,
    packSha256: meta?.packSha256,
    readStatus,
    apiErrorStatus,
    staleCache: false,
  };
}

type FetchInternals = {
  allowEtagRetry: boolean;
};

/** Client + BFF unified read (never hits `/hero-design.json` directly). */
export async function fetchHeroDesignPack(
  options: FetchHeroDesignPackOptions = {},
  internals: FetchInternals = { allowEtagRetry: true },
): Promise<HeroDesignClientPayload> {
  const cachedEtag = normalizeEtag(options.etag);
  const headers: HeadersInit = { Accept: "application/json" };
  if (cachedEtag) {
    headers["If-None-Match"] = `"${cachedEtag}"`;
  }

  const defaultSource = options.fallbackMeta?.source ?? "static";

  try {
    const res = await fetch(HERO_STOREFRONT_BFF_PATH, {
      cache: "no-store",
      headers,
    });

    const headerSource = res.headers.get(
      "x-hero-design-source",
    ) as HeroDesignReadSource | null;
    const headerStatus = parseReadStatus(res.headers.get("x-hero-read-status"));
    const headerStale = res.headers.get("x-hero-stale-cache") === "1";
    const responseEtag = normalizeEtag(res.headers.get("etag"));

    if (res.status === 304) {
      const source = headerSource ?? defaultSource;
      const etag = responseEtag ?? cachedEtag;
      if (
        etag &&
        cachedEtag &&
        etag === cachedEtag &&
        options.fallbackPack
      ) {
        return {
          source,
          etag,
          revisionId: options.fallbackMeta?.revisionId,
          packSha256: options.fallbackMeta?.packSha256,
          pack: options.fallbackPack,
          notModified: true,
          readStatus:
            parseReadStatus(res.headers.get("x-hero-read-status"), "not_modified") ??
            "not_modified",
          staleCache: headerStale,
        };
      }

      if (internals.allowEtagRetry && cachedEtag) {
        return fetchHeroDesignPack(
          { ...options, etag: undefined },
          { allowEtagRetry: false },
        );
      }

      return apiUnavailable(source, etag, options.fallbackMeta, "unavailable", 304);
    }

    if (res.ok) {
      const json = (await res.json()) as HeroDesignClientPayload & {
        pack?: unknown;
      };
      const pack = parseDesignedHeroPack(json.pack);
      const source: HeroDesignReadSource =
        json.source ?? headerSource ?? defaultSource;
      const readStatus: HeroDesignReadStatus =
        json.readStatus ??
        headerStatus ??
        parseReadStatus(res.headers.get("x-hero-read-status")) ??
        (pack ? "ok" : "unavailable");

      if (readStatus === "stale_verified_cache" && pack) {
        return {
          source,
          etag: json.etag ?? responseEtag,
          revisionId: json.revisionId,
          packSha256: json.packSha256,
          pack,
          readStatus: "stale_verified_cache",
          staleCache: true,
          staleCacheAgeMs: json.staleCacheAgeMs,
          apiErrorStatus: json.apiErrorStatus,
        };
      }

      if (pack && (readStatus === "ok" || readStatus === "not_modified")) {
        return {
          source,
          etag: json.etag ?? responseEtag,
          revisionId: json.revisionId,
          packSha256: json.packSha256,
          pack,
          readStatus: readStatus === "not_modified" ? "ok" : readStatus,
          staleCache: false,
          staleCacheAgeMs: json.staleCacheAgeMs,
          apiErrorStatus: json.apiErrorStatus,
        };
      }

      return apiUnavailable(
        source,
        json.etag ?? responseEtag,
        options.fallbackMeta,
        "unavailable",
        json.apiErrorStatus,
      );
    }

    const source = headerSource ?? defaultSource;
    const readStatus: HeroDesignReadStatus =
      source === "api" ? "unavailable" : "error";

    return apiUnavailable(source, options.etag, options.fallbackMeta, readStatus, res.status);
  } catch {
    return apiUnavailable(defaultSource, options.etag, options.fallbackMeta, "error", 0);
  }
}
