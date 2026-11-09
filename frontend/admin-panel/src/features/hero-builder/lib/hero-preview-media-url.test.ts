import { describe, expect, it } from "vitest";

import { resolveHeroPreviewMediaUrl } from "./hero-preview-media-url";

describe("resolveHeroPreviewMediaUrl", () => {
  it("prefixes reborn-5 paths with storefront origin", () => {
    const url =
      "/images/hero/reborn-5/photo-20261021-v2/H01-special-offers-desktop-16x9.webp";
    expect(resolveHeroPreviewMediaUrl(url)).toBe(
      `https://www.karzartools.com${url}`,
    );
  });

  it("leaves absolute URLs unchanged", () => {
    const abs = "https://cdn.example.com/x.webp";
    expect(resolveHeroPreviewMediaUrl(abs)).toBe(abs);
  });

  it("does not rewrite unrelated relative paths", () => {
    expect(resolveHeroPreviewMediaUrl("/admin-only/asset.png")).toBe("/admin-only/asset.png");
  });
});
