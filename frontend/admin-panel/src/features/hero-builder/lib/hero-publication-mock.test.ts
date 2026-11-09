import { beforeEach, describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api-client";

import {
  heroPublicationMockListRevisions,
  heroPublicationMockPublish,
  heroPublicationMockRollback,
  resetHeroPublicationMock,
} from "./hero-publication-mock";

describe("heroPublicationMock", () => {
  beforeEach(() => resetHeroPublicationMock("default"));

  it("publishes with step-up in default scenario", () => {
    const result = heroPublicationMockPublish(
      { expected_parent_revision_id: "11111111-1111-1111-1111-111111111111" },
      "token",
    );
    expect(result.revision_id).toBe("33333333-3333-3333-3333-333333333333");
  });

  it("rejects when API publish disabled", () => {
    resetHeroPublicationMock("api_publish_disabled");
    expect(() =>
      heroPublicationMockPublish(
        { expected_parent_revision_id: "11111111-1111-1111-1111-111111111111" },
        "token",
      ),
    ).toThrow(ApiError);
  });

  it("rejects stale parent", () => {
    resetHeroPublicationMock("stale_parent");
    expect(() =>
      heroPublicationMockPublish({ expected_parent_revision_id: "11111111-1111-1111-1111-111111111111" }, "t"),
    ).toThrow(ApiError);
  });

  it("rejects missing step-up", () => {
    resetHeroPublicationMock("default");
    expect(() =>
      heroPublicationMockPublish(
        { expected_parent_revision_id: "11111111-1111-1111-1111-111111111111" },
        null,
      ),
    ).toThrow(ApiError);
  });

  it("rejects validation_fail scenario on publish", () => {
    resetHeroPublicationMock("validation_fail");
    expect(() =>
      heroPublicationMockPublish(
        { expected_parent_revision_id: "11111111-1111-1111-1111-111111111111" },
        "token",
      ),
    ).toThrow(ApiError);
  });

  it("rejects network_fail", () => {
    resetHeroPublicationMock("network_fail");
    expect(() => heroPublicationMockListRevisions()).toThrow(ApiError);
  });

  it("rollback protects stale current revision", () => {
    resetHeroPublicationMock("stale_rollback");
    expect(() =>
      heroPublicationMockRollback(
        {
          revision_id: "22222222-2222-2222-2222-222222222222",
          expected_current_revision_id: "11111111-1111-1111-1111-111111111111",
        },
        "t",
      ),
    ).toThrow(ApiError);
  });
});
