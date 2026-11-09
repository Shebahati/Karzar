import { describe, expect, it, beforeEach } from "vitest";

import {
  acquireHeroDraftMutation,
  heroDraftMutationActive,
  releaseHeroDraftMutation,
  resetHeroDraftMutationLockForTests,
} from "./hero-draft-mutation-lock";

describe("heroDraftMutationLock", () => {
  beforeEach(() => {
    resetHeroDraftMutationLockForTests();
  });

  it("rejects overlapping save and publication", () => {
    expect(acquireHeroDraftMutation("save")).toBe(true);
    expect(acquireHeroDraftMutation("publication")).toBe(false);
    releaseHeroDraftMutation("save");
  });

  it("allows publication_sync under publication then restores parent", () => {
    expect(acquireHeroDraftMutation("publication")).toBe(true);
    expect(acquireHeroDraftMutation("publication_sync")).toBe(true);
    expect(heroDraftMutationActive()).toBe("publication_sync");
    releaseHeroDraftMutation("publication_sync");
    expect(heroDraftMutationActive()).toBe("publication");
    releaseHeroDraftMutation("publication");
    expect(heroDraftMutationActive()).toBeNull();
  });

  it("rejects duplicate publication acquire", () => {
    expect(acquireHeroDraftMutation("publication")).toBe(true);
    expect(acquireHeroDraftMutation("publication")).toBe(false);
    releaseHeroDraftMutation("publication");
  });
});
