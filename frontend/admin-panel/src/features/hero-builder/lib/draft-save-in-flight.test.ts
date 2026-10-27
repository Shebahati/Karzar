import { describe, expect, it } from "vitest";

import { useHeroBuilderStore } from "@/entities/hero";
import { hydrateProjectFromServerPack, serializeServerDraftPack, stablePackJson } from "./pack-serialization";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const fixturePath = resolve(
  __dirname,
  "../../../../../../tests/fixtures/hero_design_r0.json",
);

describe("save in-flight dirty preservation", () => {
  it("does not mark clean when edit generation advances during save", () => {
    const pack = JSON.parse(readFileSync(fixturePath, "utf-8"));
    const project = hydrateProjectFromServerPack(pack);
    const store = useHeroBuilderStore.getState();
    store.importServerDraft(project);
    const editAtSaveStart = store.getEditGeneration();
    const submitted = serializeServerDraftPack(store.project, pack);
    const submittedJson = stablePackJson(submitted);

    // Simulate edit B while save A is in flight
    store.patchConfig({ minHeight: (store.activeConfig().minHeight ?? 0) + 1 });

    const after = useHeroBuilderStore.getState();
    const current = serializeServerDraftPack(after.project, pack);
    after.markClean(editAtSaveStart);
    expect(after.dirty).toBe(true);
    expect(stablePackJson(current)).not.toBe(submittedJson);
  });
});
