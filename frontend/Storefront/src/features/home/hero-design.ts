import type { DesignedHeroPack } from "@/types/hero-design";
import {
  HERO_STOREFRONT_BFF_PATH,
  type HeroDesignClientPayload,
  type HeroDesignReadMeta,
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
  /** Keep SSR/hydration data on `304 Not Modified`. */
  fallbackPack?: DesignedHeroPack | null;
  fallbackMeta?: HeroDesignReadMeta;
};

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

    if (res.status === 304) {
      const etag =
        res.headers.get("etag")?.replace(/^"|"$/g, "") ?? options.etag;
      const source =
        (res.headers.get("x-hero-design-source") as HeroDesignReadMeta["source"]) ??
        options.fallbackMeta?.source ??
        "static";
      return {
        source,
        etag,
        revisionId: options.fallbackMeta?.revisionId,
        packSha256: options.fallbackMeta?.packSha256,
        pack: options.fallbackPack ?? null,
        notModified: true,
      };
    }

    if (!res.ok) {
      return {
        source: options.fallbackMeta?.source ?? "static",
        pack: options.fallbackPack ?? null,
        etag: options.etag,
        revisionId: options.fallbackMeta?.revisionId,
        packSha256: options.fallbackMeta?.packSha256,
      };
    }

    const json = (await res.json()) as HeroDesignClientPayload & {
      pack?: unknown;
    };
    const pack = parseDesignedHeroPack(json.pack);
    const source =
      json.source ??
      (res.headers.get("x-hero-design-source") as HeroDesignReadMeta["source"]) ??
      "static";

    return {
      source,
      etag: json.etag ?? res.headers.get("etag")?.replace(/^"|"$/g, ""),
      revisionId: json.revisionId,
      packSha256: json.packSha256,
      pack,
    };
  } catch {
    return {
      source: options.fallbackMeta?.source ?? "static",
      pack: options.fallbackPack ?? null,
      etag: options.etag,
      revisionId: options.fallbackMeta?.revisionId,
      packSha256: options.fallbackMeta?.packSha256,
    };
  }
}
