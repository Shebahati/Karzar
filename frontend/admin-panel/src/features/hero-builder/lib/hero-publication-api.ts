import type { PublishedHeroPack } from "@/entities/hero";
import { apiClient, withStepUp } from "@/lib/api-client";
import { env } from "@/config/env";

import {
  heroPublicationMockListRevisions,
  heroPublicationMockPublish,
  heroPublicationMockRollback,
  heroPublicationMockValidate,
} from "./hero-publication-mock";
import type {
  HeroPublishRequestDto,
  HeroPublishResultDto,
  HeroRevisionListDto,
  HeroRollbackRequestDto,
  HeroValidateResponseDto,
} from "./hero-publication-types";

export async function listHeroRevisions(limit = 20, offset = 0): Promise<HeroRevisionListDto> {
  if (env.USE_MOCK) {
    return heroPublicationMockListRevisions();
  }
  const { data } = await apiClient.get<HeroRevisionListDto>("/cms/hero-design/revisions", {
    params: { limit, offset },
  });
  return data;
}

export async function validateHeroPack(pack: PublishedHeroPack): Promise<HeroValidateResponseDto> {
  if (env.USE_MOCK) {
    return heroPublicationMockValidate(pack as unknown as Record<string, unknown>);
  }
  const { data } = await apiClient.post<HeroValidateResponseDto>("/cms/hero-design/validate", {
    pack_json: pack,
  });
  return data;
}

export async function publishHeroFromDraft(
  body: HeroPublishRequestDto,
  stepUpToken: string,
): Promise<HeroPublishResultDto> {
  if (env.USE_MOCK) {
    return heroPublicationMockPublish(body, stepUpToken);
  }
  const { data } = await apiClient.post<HeroPublishResultDto>(
    "/cms/hero-design/publish",
    body,
    withStepUp(stepUpToken),
  );
  return data;
}

export async function rollbackHeroToRevision(
  body: HeroRollbackRequestDto,
  stepUpToken: string,
): Promise<HeroPublishResultDto> {
  if (env.USE_MOCK) {
    return heroPublicationMockRollback(body, stepUpToken);
  }
  const { data } = await apiClient.post<HeroPublishResultDto>(
    "/cms/hero-design/rollback",
    body,
    withStepUp(stepUpToken),
  );
  return data;
}
