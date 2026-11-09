import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it, vi } from "vitest";

import type { PublishedHeroPack } from "@/entities/hero";

import {
  hydrateProjectFromServerPack,
  serializeServerDraftPack,
  stablePackJson,
} from "./pack-serialization";
import { resolveHeroPreviewMediaUrl } from "./hero-preview-media-url";

vi.mock("@/config/env", () => ({
  env: {
    API_BASE_URL: "https://api.karzartools.com/api/v1",
    STOREFRONT_MEDIA_ORIGIN: "https://www.karzartools.com",
    BACKEND_MEDIA_ORIGIN: "https://api.karzartools.com",
    USE_MOCK: false,
    MOCK_LATENCY_MS: 0,
    HERO_STUDIO_PUBLICATION_UI: false,
  },
}));

const R0_DESKTOP =
  "/images/hero/reborn-5/photo-20261021-v2/H01-special-offers-desktop-16x9.webp";
const R0_MOBILE =
  "/images/hero/reborn-5/photo-20261021-v2/H01-special-offers-mobile-4x3.webp";
const UPLOAD =
  "/static/uploads/hero-studio/slide-a/desktop/abc123.webp";

describe("resolveHeroPreviewMediaUrl", () => {
  it("resolves R0 desktop against Storefront origin", () => {
    expect(resolveHeroPreviewMediaUrl(R0_DESKTOP)).toBe(
      `https://www.karzartools.com${R0_DESKTOP}`,
    );
  });

  it("resolves R0 mobile against Storefront origin", () => {
    expect(resolveHeroPreviewMediaUrl(R0_MOBILE)).toBe(
      `https://www.karzartools.com${R0_MOBILE}`,
    );
  });

  it("resolves backend upload paths against API origin", () => {
    expect(resolveHeroPreviewMediaUrl(UPLOAD)).toBe(
      `https://api.karzartools.com${UPLOAD}`,
    );
  });

  it("preserves full HTTPS media URLs", () => {
    const abs = "https://cdn.example.com/x.webp";
    expect(resolveHeroPreviewMediaUrl(abs)).toBe(abs);
  });

  it("rejects non-http(s) absolute URLs", () => {
    expect(resolveHeroPreviewMediaUrl("javascript:alert(1)")).toBeNull();
    expect(resolveHeroPreviewMediaUrl("data:image/png;base64,abc")).toBeNull();
  });

  it("rejects protocol-relative URLs", () => {
    expect(resolveHeroPreviewMediaUrl("//evil.example/image.webp")).toBeNull();
  });

  it("does not rewrite unrelated Admin-local paths", () => {
    expect(resolveHeroPreviewMediaUrl("/admin-only/asset.png")).toBe("/admin-only/asset.png");
  });

  it("handles empty and missing URLs", () => {
    expect(resolveHeroPreviewMediaUrl("")).toBeNull();
    expect(resolveHeroPreviewMediaUrl("   ")).toBeNull();
    expect(resolveHeroPreviewMediaUrl(null)).toBeNull();
    expect(resolveHeroPreviewMediaUrl(undefined)).toBeNull();
  });

  it("preserves query strings and URL fragments on storefront paths", () => {
    const withQuery = `${R0_DESKTOP}?v=2&cache=1`;
    expect(resolveHeroPreviewMediaUrl(withQuery)).toBe(
      `https://www.karzartools.com${withQuery}`,
    );
    const withHash = `${UPLOAD}#thumb`;
    expect(resolveHeroPreviewMediaUrl(withHash)).toBe(
      `https://api.karzartools.com${withHash}`,
    );
  });
});

describe("draft pack serialization", () => {
  it("does not rewrite relative media URLs in serialized draft JSON", () => {
    const fixturePath = join(
      __dirname,
      "../../../../../../tests/fixtures/hero_design_r0.json",
    );
    const pack = JSON.parse(readFileSync(fixturePath, "utf-8")) as PublishedHeroPack;
    const project = hydrateProjectFromServerPack(pack);
    const serialized = stablePackJson(serializeServerDraftPack(project, pack));
    expect(serialized).not.toContain("https://www.karzartools.com/images/hero");
    expect(serialized).not.toContain("https://api.karzartools.com/static/uploads");
    expect(serialized).toMatch(/"imageUrl"\s*:\s*"\/images\/hero\//);
  });
});

describe("Admin production CSP", () => {
  it("permits HTTPS preview images", () => {
    const middlewareSrc = readFileSync(
      join(__dirname, "../../../middleware.ts"),
      "utf8",
    );
    expect(middlewareSrc).toMatch(/img-src[^;]*https:/);
  });
});
