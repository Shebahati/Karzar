import { describe, expect, it } from "vitest";

import {
  consumeInitialLoadSlot,
  resolveSaveCompletion,
  shouldApplyServerDraftLoad,
} from "./draft-lifecycle";

describe("draft lifecycle guards", () => {
  it("allows only one initial load slot per mount", () => {
    expect(consumeInitialLoadSlot(false)).toBe(true);
    expect(consumeInitialLoadSlot(true)).toBe(false);
  });

  it("ignores stale load epochs", () => {
    expect(
      shouldApplyServerDraftLoad({
        responseEpoch: 1,
        activeEpoch: 2,
        localEditGeneration: 0,
        editGenerationAtLoadStart: 0,
      }),
    ).toBe("ignore_stale_epoch");
  });

  it("ignores out-of-order GET when local edits exist", () => {
    expect(
      shouldApplyServerDraftLoad({
        responseEpoch: 2,
        activeEpoch: 2,
        localEditGeneration: 3,
        editGenerationAtLoadStart: 0,
      }),
    ).toBe("ignore_local_edits");
  });

  it("keeps dirty when edits happened during save", () => {
    const result = resolveSaveCompletion({
      editGenerationAtSaveStart: 1,
      currentEditGeneration: 2,
      submittedPackJson: "{}",
      currentPackJson: "{}",
    });
    expect(result.markClean).toBe(false);
    expect(result.notifyPartial).toBe(true);
  });

  it("marks clean only when generation and payload unchanged", () => {
    const payload = "{\"version\":1}";
    const result = resolveSaveCompletion({
      editGenerationAtSaveStart: 4,
      currentEditGeneration: 4,
      submittedPackJson: payload,
      currentPackJson: payload,
    });
    expect(result.markClean).toBe(true);
  });
});


  it("blocks applying initial load when user edited during pending GET", () => {
    expect(
      shouldApplyServerDraftLoad({
        responseEpoch: 1,
        activeEpoch: 1,
        localEditGeneration: 2,
        editGenerationAtLoadStart: 0,
      }),
    ).toBe("ignore_local_edits");
  });
