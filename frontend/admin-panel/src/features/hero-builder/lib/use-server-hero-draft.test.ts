import { describe, expect, it } from "vitest";

import { shouldApplyServerDraftLoad } from "./draft-lifecycle";

describe("useServerHeroDraft load boundary", () => {
  it("does not treat ignored load as baseline-ready (decision gate)", () => {
    const decision = shouldApplyServerDraftLoad({
      responseEpoch: 1,
      activeEpoch: 1,
      localEditGeneration: 3,
      editGenerationAtLoadStart: 0,
    });
    expect(decision).toBe("ignore_local_edits");
  });
});
