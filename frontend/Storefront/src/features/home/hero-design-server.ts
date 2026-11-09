import "server-only";
import { createHash } from "node:crypto";
import { promises as fs } from "node:fs";
import path from "node:path";
import { parseDesignedHeroPack } from "@/features/home/hero-design";
import {
  isPermanentHeroApiFailure,
  isTransientHeroApiFailure,
  resolveHeroDesignReadSource,
  VERIFIED_API_HERO_CACHE_MAX_AGE_MS,
  type HeroDesignReadMeta,
  type HeroDesignReadSource,
  type HeroDesignReadStatus,
} from "@/features/home/hero-design-source";
import type { DesignedHeroPack } from "@/types/hero-design";

export type PublishedHeroDesignRead = HeroDesignReadMeta & {
  pack: DesignedHeroPack | null;
  loadedAtMs: number | null;
};

export type HeroDesignPackApiFetchResult = {
  ok: boolean;
  status: number;
  notModified?: boolean;
  etag?: string;
  revisionId?: string;
  packSha256?: string;
  pack?: DesignedHeroPack | null;
  invalidPack?: boolean;
};

type StorefrontHeroDesignApiBody = {
  revision_id?: string;
  etag?: string;
  pack_sha256?: string;
  pack?: unknown;
};

type VerifiedApiHeroCache = {
  pack: DesignedHeroPack;
  etag: string;
  revisionId?: string;
  packSha256?: string;
  verifiedAtMs: number;
};

const DEFAULT_API_TIMEOUT_MS = 8_000;

let lastStorefrontHeroEtag: string | undefined;
let verifiedApiHeroCache: VerifiedApiHeroCache | null = null;
let staticFileEtag: string | undefined;
let staticFilePack: DesignedHeroPack | null = null;

/** Test-only: clear in-process API hero cache between cases. */
export function resetHeroDesignApiCacheForTests(): void {
  verifiedApiHeroCache = null;
  lastStorefrontHeroEtag = undefined;
  staticFileEtag = undefined;
  staticFilePack = null;
}

function normalizeEtag(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  return value.replace(/^"|"$/g, "");
}

function resolveHeroDesignApiBaseUrl(): string {
  const raw =
    process.env.HERO_DESIGN_API_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    "https://api.karzartools.com/api/v1";
  return raw.replace(/\/$/, "");
}

function staticHeroDesignPath(): string {
  return path.join(process.cwd(), "public", "hero-design.json");
}

async function sha256FileHex(filePath: string): Promise<string> {
  const bytes = await fs.readFile(filePath);
  return createHash("sha256").update(bytes).digest("hex");
}

function cacheStillFresh(cache: VerifiedApiHeroCache): boolean {
  return Date.now() - cache.verifiedAtMs <= VERIFIED_API_HERO_CACHE_MAX_AGE_MS;
}

function tryStaleVerifiedCache(
  apiErrorStatus: number,
): (PublishedHeroDesignRead & { notModified?: boolean }) | null {
  if (!verifiedApiHeroCache || !isTransientHeroApiFailure(apiErrorStatus)) {
    return null;
  }
  if (!cacheStillFresh(verifiedApiHeroCache)) {
    return null;
  }
  const ageMs = Date.now() - verifiedApiHeroCache.verifiedAtMs;
  return {
    source: "api",
    pack: verifiedApiHeroCache.pack,
    loadedAtMs: Date.now(),
    etag: verifiedApiHeroCache.etag,
    revisionId: verifiedApiHeroCache.revisionId,
    packSha256: verifiedApiHeroCache.packSha256,
    readStatus: "stale_verified_cache",
    staleCache: true,
    staleCacheAgeMs: ageMs,
    apiErrorStatus,
  };
}

function clearVerifiedApiCache(): void {
  verifiedApiHeroCache = null;
  lastStorefrontHeroEtag = undefined;
}

function storeVerifiedApiCache(
  pack: DesignedHeroPack,
  etag: string,
  revisionId?: string,
  packSha256?: string,
): void {
  lastStorefrontHeroEtag = etag;
  verifiedApiHeroCache = {
    pack,
    etag,
    revisionId,
    packSha256,
    verifiedAtMs: Date.now(),
  };
}

/** Revision-aware read against FastAPI `GET /storefront/hero-design`. */
export async function fetchHeroDesignPackFromApi(
  baseUrl: string,
  etag?: string,
  timeoutMs: number = DEFAULT_API_TIMEOUT_MS,
): Promise<HeroDesignPackApiFetchResult> {
  const url = `${baseUrl.replace(/\/$/, "")}/storefront/hero-design`;
  const headers: HeadersInit = {};
  const ifNoneMatch = normalizeEtag(etag);
  if (ifNoneMatch) {
    headers["If-None-Match"] = `"${ifNoneMatch}"`;
  }

  try {
    const response = await fetch(url, {
      headers,
      next: { revalidate: 60 },
      signal: AbortSignal.timeout(timeoutMs),
    });

    const responseEtag = normalizeEtag(response.headers.get("etag"));

    if (response.status === 304) {
      return {
        ok: true,
        status: 304,
        notModified: true,
        etag: responseEtag ?? ifNoneMatch,
      };
    }

    if (!response.ok) {
      return { ok: false, status: response.status };
    }

    const body = (await response.json()) as StorefrontHeroDesignApiBody;
    const pack = parseDesignedHeroPack(body.pack ?? body);
    const mergedEtag = responseEtag ?? normalizeEtag(body.etag);

    if (!pack || !mergedEtag) {
      return {
        ok: false,
        status: 422,
        invalidPack: true,
        etag: mergedEtag,
        revisionId: body.revision_id,
      };
    }

    return {
      ok: true,
      status: response.status,
      etag: mergedEtag,
      revisionId: body.revision_id,
      packSha256: body.pack_sha256 ?? mergedEtag,
      pack,
    };
  } catch {
    return { ok: false, status: 0 };
  }
}

async function readPublishedHeroDesignPackFromFile(): Promise<PublishedHeroDesignRead> {
  const loadedAtMs = Date.now();
  const source: HeroDesignReadSource = "static";
  try {
    const filePath = staticHeroDesignPath();
    const fileEtag = await sha256FileHex(filePath);
    const raw = await fs.readFile(filePath, "utf8");
    const pack = parseDesignedHeroPack(JSON.parse(raw) as unknown);
    staticFileEtag = fileEtag;
    staticFilePack = pack;
    return {
      source,
      pack,
      loadedAtMs: pack ? loadedAtMs : null,
      etag: fileEtag,
      packSha256: fileEtag,
      readStatus: pack ? "ok" : "unavailable",
    };
  } catch {
    return { source, pack: null, loadedAtMs: null, readStatus: "unavailable" };
  }
}

export type ReadPublishedHeroDesignOptions = {
  /** When set (e.g. from BFF `If-None-Match`), return `notModified` if etag still matches. */
  ifNoneMatch?: string;
};

function buildFromVerifiedCache(
  status: HeroDesignReadStatus = "ok",
): PublishedHeroDesignRead {
  const cache = verifiedApiHeroCache!;
  return {
    source: "api",
    pack: cache.pack,
    loadedAtMs: Date.now(),
    etag: cache.etag,
    revisionId: cache.revisionId,
    packSha256: cache.packSha256,
    readStatus: status,
    staleCache: status === "stale_verified_cache",
    staleCacheAgeMs:
      status === "stale_verified_cache"
        ? Date.now() - cache.verifiedAtMs
        : undefined,
  };
}

async function readApiModePack(
  options: ReadPublishedHeroDesignOptions,
): Promise<PublishedHeroDesignRead & { notModified?: boolean }> {
  const baseUrl = resolveHeroDesignApiBaseUrl();
  const clientEtag = normalizeEtag(options.ifNoneMatch);
  const conditionalEtag = clientEtag ?? lastStorefrontHeroEtag;

  let apiResult = await fetchHeroDesignPackFromApi(baseUrl, conditionalEtag);

  if (apiResult.notModified) {
    const etag = apiResult.etag;
    if (verifiedApiHeroCache && etag && verifiedApiHeroCache.etag === etag) {
      return { ...buildFromVerifiedCache("ok"), notModified: true };
    }
    apiResult = await fetchHeroDesignPackFromApi(baseUrl, undefined);
  }

  if (apiResult.ok && apiResult.pack && apiResult.etag) {
    storeVerifiedApiCache(
      apiResult.pack,
      apiResult.etag,
      apiResult.revisionId,
      apiResult.packSha256,
    );
    return {
      source: "api",
      pack: apiResult.pack,
      loadedAtMs: Date.now(),
      etag: apiResult.etag,
      revisionId: apiResult.revisionId,
      packSha256: apiResult.packSha256,
      readStatus: "ok",
    };
  }

  const status = apiResult.status;
  if (isPermanentHeroApiFailure(status) || apiResult.invalidPack) {
    clearVerifiedApiCache();
    return {
      source: "api",
      pack: null,
      loadedAtMs: null,
      readStatus: "unavailable",
      apiErrorStatus: status,
    };
  }

  const stale = tryStaleVerifiedCache(status);
  if (stale) {
    return stale;
  }

  return {
    source: "api",
    pack: null,
    loadedAtMs: null,
    readStatus: "error",
    apiErrorStatus: status,
  };
}

/**
 * Read the hero pack for SSR / BFF.
 * Default: `public/hero-design.json`. API mode: FastAPI published revision only (no static fallback).
 */
export async function readPublishedHeroDesignPack(
  options: ReadPublishedHeroDesignOptions = {},
): Promise<PublishedHeroDesignRead & { notModified?: boolean }> {
  const source = resolveHeroDesignReadSource();
  if (source === "static") {
    const clientEtag = normalizeEtag(options.ifNoneMatch);
    if (clientEtag && staticFileEtag && clientEtag === staticFileEtag && staticFilePack) {
      return {
        source,
        pack: staticFilePack,
        loadedAtMs: Date.now(),
        etag: staticFileEtag,
        packSha256: staticFileEtag,
        readStatus: "not_modified",
        notModified: true,
      };
    }
    return readPublishedHeroDesignPackFromFile();
  }

  return readApiModePack(options);
}
