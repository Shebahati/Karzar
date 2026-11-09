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
  const revisionId = initialMeta?.revisionId;

  return useQuery({
    queryKey: heroDesignKeys.pack(source, revisionId),
    queryFn: async ({ client }): Promise<HeroDesignClientPayload> => {
      const previous = client.getQueryData<HeroDesignClientPayload>(
        heroDesignKeys.pack(source, revisionId),
      );
      const fallbackPack = previous?.pack ?? initialData ?? null;
      const fallbackMeta: HeroDesignReadMeta | undefined = previous
        ? {
            source: previous.source,
            etag: previous.etag,
            revisionId: previous.revisionId,
            packSha256: previous.packSha256,
          }
        : initialMeta;

      return fetchHeroDesignPack({
        etag: previous?.etag ?? initialMeta?.etag,
        fallbackPack,
        fallbackMeta,
      });
    },
    staleTime: 30_000,
    retry: false,
    select: (payload) => payload.pack,
    initialData: initialData
      ? ({
          source,
          etag: initialMeta?.etag,
          revisionId: initialMeta?.revisionId,
          packSha256: initialMeta?.packSha256,
          pack: initialData,
        } satisfies HeroDesignClientPayload)
      : undefined,
    initialDataUpdatedAt: initialData != null ? initialDataUpdatedAt : undefined,
  });
}
