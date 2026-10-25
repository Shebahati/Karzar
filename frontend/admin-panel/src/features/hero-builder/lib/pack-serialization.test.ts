import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { HERO_SLIDE_SLOT_COUNT } from "@/entities/hero";
import { projectFromPublishedPack } from "./pack-serialization";

const fixturePath = resolve(
  __dirname,
  "../../../../../../tests/fixtures/hero_design_r0.json",
);

describe("projectFromPublishedPack", () => {
  it("preserves canonical R0 slide ids through hydration", () => {
    const pack = JSON.parse(readFileSync(fixturePath, "utf-8")) as Parameters<
      typeof projectFromPublishedPack
    >[0];
    const project = projectFromPublishedPack(pack);
    const filled = project.slides.filter((s) => !s.isPlaceholder);
    expect(filled.length).toBe(HERO_SLIDE_SLOT_COUNT);
    const ids = filled.map((s) => s.id).sort();
    const expected = pack.slides.map((s) => s.id).sort();
    expect(ids).toEqual(expected);
  });
});
