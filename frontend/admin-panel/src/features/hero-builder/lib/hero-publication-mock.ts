import { ApiError } from "@/lib/api-client";

import type {
  HeroPublishRequestDto,
  HeroPublishResultDto,
  HeroRevisionListDto,
  HeroRollbackRequestDto,
  HeroValidateResponseDto,
} from "./hero-publication-types";

const R0_ID = "11111111-1111-1111-1111-111111111111";
const R1_ID = "22222222-2222-2222-2222-222222222222";

export type HeroPublicationMockScenario =
  | "default"
  | "api_publish_disabled"
  | "step_up_required"
  | "stale_parent"
  | "stale_rollback"
  | "validation_fail"
  | "network_fail";

type MockState = {
  scenario: HeroPublicationMockScenario;
  publishedRevisionId: string;
  publishedAt: string;
  etag: string;
  revisions: HeroRevisionListDto["items"];
  apiPublishEnabled: boolean;
};

let state: MockState = createDefaultState();

function createDefaultState(): MockState {
  const now = "2026-11-09T08:00:00.000Z";
  return {
    scenario: "default",
    publishedRevisionId: R0_ID,
    publishedAt: now,
    etag: "etag-r0-mock",
    apiPublishEnabled: true,
    revisions: [
      {
        id: R0_ID,
        status: "published",
        pack_sha256: "sha-r0",
        created_at: "2026-10-21T09:18:00.000Z",
        created_by: 1,
        publish_comment: "R0 seed",
      },
      {
        id: R1_ID,
        status: "published",
        pack_sha256: "sha-r1",
        created_at: "2026-10-22T10:00:00.000Z",
        created_by: 1,
        publish_comment: "Campaign tweak",
      },
    ],
  };
}

export function resetHeroPublicationMock(scenario: HeroPublicationMockScenario = "default"): void {
  state = createDefaultState();
  state.scenario = scenario;
  if (scenario === "api_publish_disabled") {
    state.apiPublishEnabled = false;
  }
}

export function heroPublicationMockListRevisions(): HeroRevisionListDto {
  failIfNetwork();
  return { items: [...state.revisions], total: state.revisions.length };
}

export function heroPublicationMockValidate(packJson: Record<string, unknown>): HeroValidateResponseDto {
  failIfNetwork();
  if (state.scenario === "validation_fail") {
    return {
      valid: false,
      errors: [{ field: "slides[0].config", message: "mock validation failure" }],
    };
  }
  const slides = packJson.slides;
  if (!Array.isArray(slides) || slides.length < 1) {
    return { valid: false, errors: [{ field: "slides", message: "at least one slide required" }] };
  }
  return { valid: true, errors: [] };
}

export function heroPublicationMockPublish(
  body: HeroPublishRequestDto,
  stepUpToken: string | null,
): HeroPublishResultDto {
  failIfNetwork();
  if (!state.apiPublishEnabled || state.scenario === "api_publish_disabled") {
    throw new ApiError({
      status: 403,
      code: "FORBIDDEN",
      message: "Hero Studio API publish is disabled",
      fieldErrors: { HERO_STUDIO_API_PUBLISH: "hero_publish_disabled" },
    });
  }
  if (!stepUpToken || state.scenario === "step_up_required") {
    throw new ApiError({
      status: 403,
      code: "STEP_UP_REQUIRED",
      message: "Step-up required",
    });
  }
  if (state.scenario === "stale_parent" || body.expected_parent_revision_id !== state.publishedRevisionId) {
    throw new ApiError({
      status: 409,
      code: "CONFLICT",
      message: "Published parent revision mismatch",
    });
  }
  if (state.scenario === "validation_fail") {
    throw new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Pack invalid",
      fieldErrors: { pack: "mock validation failure" },
    });
  }
  const newId = "33333333-3333-3333-3333-333333333333";
  const published_at = new Date().toISOString();
  state.publishedRevisionId = newId;
  state.publishedAt = published_at;
  state.etag = "etag-r2-mock";
  state.revisions.unshift({
    id: newId,
    status: "published",
    pack_sha256: "sha-r2",
    created_at: published_at,
    created_by: 1,
    publish_comment: body.publish_comment ?? null,
  });
  return { revision_id: newId, etag: state.etag, published_at };
}

export function heroPublicationMockRollback(
  body: HeroRollbackRequestDto,
  stepUpToken: string | null,
): HeroPublishResultDto {
  failIfNetwork();
  if (!state.apiPublishEnabled) {
    throw new ApiError({
      status: 403,
      code: "FORBIDDEN",
      message: "Hero Studio API publish is disabled",
      fieldErrors: { HERO_STUDIO_API_PUBLISH: "hero_publish_disabled" },
    });
  }
  if (!stepUpToken) {
    throw new ApiError({
      status: 403,
      code: "STEP_UP_REQUIRED",
      message: "Step-up required",
    });
  }
  if (state.scenario === "stale_rollback" || body.expected_current_revision_id !== state.publishedRevisionId) {
    throw new ApiError({
      status: 409,
      code: "CONFLICT",
      message: "Current published revision mismatch",
    });
  }
  const target = state.revisions.find((r) => r.id === body.revision_id);
  if (!target) {
    throw new ApiError({
      status: 404,
      code: "NOT_FOUND",
      message: "Revision not found",
    });
  }
  const published_at = new Date().toISOString();
  state.publishedRevisionId = target.id;
  state.publishedAt = published_at;
  state.etag = `etag-rollback-${target.id.slice(0, 8)}`;
  return { revision_id: target.id, etag: state.etag, published_at };
}

export function heroPublicationMockPublishedPointer() {
  const rev = state.revisions.find((r) => r.id === state.publishedRevisionId);
  return {
    revision_id: state.publishedRevisionId,
    etag: state.etag,
    published_at: state.publishedAt,
    publish_comment: rev?.publish_comment ?? null,
  };
}

function failIfNetwork() {
  if (state.scenario === "network_fail") {
    throw new ApiError({
      status: 0,
      code: "INTERNAL_ERROR",
      message: "network",
    });
  }
}
