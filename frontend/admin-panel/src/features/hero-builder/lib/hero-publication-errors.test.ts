import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api-client";

import {
  classifyHeroPublicationError,
  heroPublicationErrorMessageFa,
} from "./hero-publication-errors";

describe("heroPublicationErrorMessageFa", () => {
  it("maps 403 hero publish gate", () => {
    const err = new ApiError({
      status: 403,
      code: "FORBIDDEN",
      message: "disabled",
      fieldErrors: { HERO_STUDIO_API_PUBLISH: "hero_publish_disabled" },
    });
    expect(classifyHeroPublicationError(err)).toBe("forbidden");
    expect(heroPublicationErrorMessageFa(err)).toMatch(/HERO_STUDIO_API_PUBLISH/);
  });

  it("maps step-up required", () => {
    const err = new ApiError({ status: 403, code: "STEP_UP_REQUIRED", message: "step" });
    expect(classifyHeroPublicationError(err)).toBe("step_up");
  });

  it("maps stale 409", () => {
    const err = new ApiError({ status: 409, code: "CONFLICT", message: "stale" });
    expect(heroPublicationErrorMessageFa(err)).toMatch(/عوض شده/);
  });

  it("maps network", () => {
    const err = new ApiError({ status: 0, code: "INTERNAL_ERROR", message: "x" });
    expect(heroPublicationErrorMessageFa(err)).toMatch(/ارتباط/);
  });

  it("maps 401 auth", () => {
    const err = new ApiError({ status: 401, code: "UNAUTHORIZED", message: "auth" });
    expect(classifyHeroPublicationError(err)).toBe("auth");
  });

  it("maps 412 draft lock stale", () => {
    const err = new ApiError({ status: 412, code: "PRECONDITION_FAILED", message: "etag" });
    expect(classifyHeroPublicationError(err)).toBe("stale");
  });

  it("maps 422 validation", () => {
    const err = new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "invalid",
      fieldErrors: { pack: "bad" },
    });
    expect(classifyHeroPublicationError(err)).toBe("validation");
  });
});
