"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchHeroDesignPack } from "@/features/home/hero-design";
import { heroDesignKeys } from "@/features/home/hero-design-keys";
import type {
  HeroDesignClientPayload,
  HeroDesignReadMeta,
} from "@/features/home/hero-design-source";
import type { DesignedHeroPack } from "@/types/hero-design";

export function useDesignedHeroPack(
  initialData?: DesignedHeroPack | null,
  initialDataUpdatedAt?: number,
  initialMeta?: HeroDesignReadMeta,
) {
  const source = initialMeta?.source ?? "static";

  const query = useQuery({
    queryKey: heroDesignKeys.pack(source),
    queryFn: async ({ client }): Promise<HeroDesignClientPayload> => {
      const previous = client.getQueryData<HeroDesignClientPayload>(
        heroDesignKeys.pack(source),
      );
      const fallbackPack = previous?.pack ?? initialData ?? null;
      const fallbackMeta: HeroDesignReadMeta | undefined = previous
        ? {
            source: previous.source,
            etag: previous.etag,
            revisionId: previous.revisionId,
            packSha256: previous.packSha256,
            readStatus: previous.readStatus,
            staleCache: previous.staleCache,
            staleCacheAgeMs: previous.staleCacheAgeMs,
            apiErrorStatus: previous.apiErrorStatus,
          }
        : initialMeta;

      const result = await fetchHeroDesignPack({
        etag: previous?.etag ?? initialMeta?.etag,
        revisionId: previous?.revisionId ?? initialMeta?.revisionId,
        fallbackPack,
        fallbackMeta,
      });

      if (
        previous?.revisionId &&
        result.revisionId &&
        previous.revisionId !== result.revisionId
      ) {
        return { ...result, notModified: false };
      }

      return result;
    },
    staleTime: 30_000,
    retry: false,
    initialData: initialData
      ? ({
          source,
          etag: initialMeta?.etag,
          revisionId: initialMeta?.revisionId,
          packSha256: initialMeta?.packSha256,
          readStatus: initialMeta?.readStatus ?? "ok",
          pack: initialData,
        } satisfies HeroDesignClientPayload)
      : undefined,
    initialDataUpdatedAt: initialData != null ? initialDataUpdatedAt : undefined,
  });

  const payload = query.data;

  return {
    ...query,
    pack: payload?.pack ?? null,
    readSource: payload?.source ?? source,
    readStatus: payload?.readStatus,
    revisionId: payload?.revisionId,
    etag: payload?.etag,
    staleCache: payload?.staleCache,
  };
}
