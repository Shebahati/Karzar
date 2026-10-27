import { apiClient } from "@/lib/api-client";
import { env } from "@/config/env";
import type { PublishedHeroPack } from "@/entities/hero";

export const DRAFT_ETAG_PREFIX = "hero-draft-";

export function formatDraftEtag(lockVersion: number): string {
  return `"${DRAFT_ETAG_PREFIX}${lockVersion}"`;
}

export type HeroDraftReadDto = {
  base_revision_id: string | null;
  draft_json: PublishedHeroPack;
  lock_version: number;
  updated_at: string;
};

export type HeroDraftLoadResult = {
  draft: HeroDraftReadDto;
  etag: string;
};

function etagFromResponse(headers: Record<string, unknown>, lockVersion: number): string {
  const raw = headers.etag ?? headers.ETag;
  if (typeof raw === "string" && raw.length) return raw;
  return formatDraftEtag(lockVersion);
}

export async function loadHeroDraft(): Promise<HeroDraftLoadResult> {
  if (env.USE_MOCK) {
    throw new Error("پیش‌نویس سرور در حالت mock در دسترس نیست");
  }
  const { data, headers } = await apiClient.get<HeroDraftReadDto>("/cms/hero-design/draft");
  const etag = etagFromResponse(headers as Record<string, unknown>, data.lock_version);
  return { draft: data, etag };
}

export async function saveHeroDraft(
  pack: PublishedHeroPack,
  ifMatch: string,
): Promise<HeroDraftLoadResult> {
  if (env.USE_MOCK) {
    throw new Error("ذخیرهٔ پیش‌نویس سرور در حالت mock در دسترس نیست");
  }
  const { data, headers } = await apiClient.put<HeroDraftReadDto>(
    "/cms/hero-design/draft",
    { pack_json: pack },
    { headers: { "If-Match": ifMatch } },
  );
  const etag = etagFromResponse(headers as Record<string, unknown>, data.lock_version);
  return { draft: data, etag };
}
