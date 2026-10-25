import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { PublishedHeroPack } from "@/entities/hero";
import { useHeroBuilderStore } from "@/entities/hero";
import {
  hydrateProjectFromServerPack,
  serializeServerDraftPack,
  stablePackJson,
} from "./pack-serialization";

const fixturePath = resolve(
  __dirname,
  "../../../../../../tests/fixtures/hero_design_r0.json",
);

describe("server draft pack serialization", () => {
  it("round-trips R0 fixture without loss when no edits", () => {
    const pack = JSON.parse(readFileSync(fixturePath, "utf-8")) as PublishedHeroPack;
    const project = hydrateProjectFromServerPack(pack);
    const exported = serializeServerDraftPack(project, pack);
    expect(stablePackJson(exported)).toBe(stablePackJson(pack));
  });

  it("preserves publishedAt and dock extras through store import/export", () => {
    const pack = JSON.parse(readFileSync(fixturePath, "utf-8")) as PublishedHeroPack;
    const project = hydrateProjectFromServerPack(pack);
    useHeroBuilderStore.getState().importServerDraft(project);
    const fromStore = serializeServerDraftPack(useHeroBuilderStore.getState().project, pack);
    expect(fromStore.publishedAt).toBe(pack.publishedAt);
    expect(fromStore.categoryDock.categories.length).toBe(pack.categoryDock.categories.length);
    expect(stablePackJson(fromStore)).toBe(stablePackJson(pack));
  });
});
