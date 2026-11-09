import "server-only";
import { createHash } from "node:crypto";
import { promises as fs } from "node:fs";
import path from "node:path";
import { parseDesignedHeroPack } from "@/features/home/hero-design";
import {
  resolveHeroDesignReadSource,
  type HeroDesignReadMeta,
  type HeroDesignReadSource,
} from "@/features/home/hero-design-source";
import type { DesignedHeroPack } from "@/types/hero-design";

export type PublishedHeroDesignRead = HeroDesignReadMeta & {
  pack: DesignedHeroPack | null;
  loadedAtMs: number | null;
  /** Set when API mode could not return a pack and no verified in-process cache exists. */
  apiErrorStatus?: number;
};

export type HeroDesignPackApiFetchResult = {
  ok: boolean;
  status: number;
  notModified?: boolean;
  etag?: string;
  revisionId?: string;
  packSha256?: string;
  pack?: DesignedHeroPack | null;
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
    };
  } catch {
    return { source, pack: null, loadedAtMs: null };
  }
}

export type ReadPublishedHeroDesignOptions = {
  /** When set (e.g. from BFF `If-None-Match`), return `notModified` if etag still matches. */
  ifNoneMatch?: string;
};

function buildFromVerifiedCache(): PublishedHeroDesignRead {
  return {
    source: "api",
    pack: verifiedApiHeroCache!.pack,
    loadedAtMs: Date.now(),
    etag: verifiedApiHeroCache!.etag,
    revisionId: verifiedApiHeroCache!.revisionId,
    packSha256: verifiedApiHeroCache!.packSha256,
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
        notModified: true,
      };
    }
    return readPublishedHeroDesignPackFromFile();
  }

  const clientEtag = normalizeEtag(options.ifNoneMatch);
  const apiEtag = clientEtag ?? lastStorefrontHeroEtag;
  const apiResult = await fetchHeroDesignPackFromApi(
    resolveHeroDesignApiBaseUrl(),
    apiEtag,
  );

  if (apiResult.notModified) {
    const etag = apiResult.etag;
    if (verifiedApiHeroCache && etag && verifiedApiHeroCache.etag === etag) {
      return { ...buildFromVerifiedCache(), notModified: true };
    }
    return {
      source: "api",
      pack: null,
      loadedAtMs: null,
      etag,
      apiErrorStatus: 304,
    };
  }

  if (apiResult.ok && apiResult.pack && apiResult.etag) {
    lastStorefrontHeroEtag = apiResult.etag;
    verifiedApiHeroCache = {
      pack: apiResult.pack,
      etag: apiResult.etag,
      revisionId: apiResult.revisionId,
      packSha256: apiResult.packSha256,
    };
    return {
      source: "api",
      pack: apiResult.pack,
      loadedAtMs: Date.now(),
      etag: apiResult.etag,
      revisionId: apiResult.revisionId,
      packSha256: apiResult.packSha256,
    };
  }

  if (verifiedApiHeroCache) {
    return buildFromVerifiedCache();
  }

  return {
    source: "api",
    pack: null,
    loadedAtMs: null,
    apiErrorStatus: apiResult.status,
  };
}
