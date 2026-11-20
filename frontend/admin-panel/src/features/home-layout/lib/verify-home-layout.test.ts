import { describe, expect, it } from "vitest";
import { matchesPublishedHomeLayout } from "./verify-home-layout";
import { createDefaultHomeLayoutPack } from "@/entities/home-layout";

describe("home-layout publish parity", () => {
  const base = {
    ...createDefaultHomeLayoutPack(),
    publishedAt: "2026-11-17T10:00:00.000Z",
  };

  it("accepts the exact same published content", () => {
    expect(matchesPublishedHomeLayout(base, structuredClone(base))).toBe(true);
  });

  it("rejects the image-baked default with a null revision", () => {
    expect(matchesPublishedHomeLayout(base, createDefaultHomeLayoutPack())).toBe(false);
  });

  it("rejects an outdated or still-enabled carousel", () => {
    const changed = structuredClone(base);
    const industrial = changed.sections.find((s) => s.id === "carousel-industrial");
    if (industrial) industrial.enabled = false;
    expect(matchesPublishedHomeLayout(base, changed)).toBe(false);
  });

  it("rejects missing or malformed responses", () => {
    expect(matchesPublishedHomeLayout(base, null)).toBe(false);
    expect(matchesPublishedHomeLayout(base, { version: 1, publishedAt: base.publishedAt })).toBe(false);
  });
});
