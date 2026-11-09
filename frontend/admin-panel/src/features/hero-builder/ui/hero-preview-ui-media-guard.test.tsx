import { describe, expect, it, vi, beforeEach } from "vitest";
import { render } from "@testing-library/react";

import {
  createDefaultProject,
  useHeroBuilderStore,
  type HeroBuilderConfig,
} from "@/entities/hero";

import { HeroPreview } from "./hero-preview";
import { HeroSlidePicker } from "./hero-slide-picker";

vi.mock("@/config/env", () => ({
  env: {
    API_BASE_URL: "https://api.karzartools.com/api/v1",
    STOREFRONT_MEDIA_ORIGIN: "https://www.karzartools.com",
    BACKEND_MEDIA_ORIGIN: "https://api.karzartools.com",
    USE_MOCK: true,
    MOCK_LATENCY_MS: 0,
    HERO_STUDIO_PUBLICATION_UI: false,
  },
}));

vi.mock("../lib/reborn-five-contract", () => ({
  isServerRebornFiveDraftMode: () => false,
  isCanonicalRebornSlideId: () => true,
  REBORN_FIVE_CONTRACT_HINT_FA: "contract",
}));

function unsafeSrcs(container: HTMLElement): string[] {
  return Array.from(container.querySelectorAll("img")).map(
    (img) => img.getAttribute("src") ?? "",
  );
}

function assertNoRejectedUrlsInImgs(container: HTMLElement, rejected: string[]) {
  for (const src of unsafeSrcs(container)) {
    for (const bad of rejected) {
      expect(src).not.toContain(bad);
    }
    expect(src).not.toMatch(/^\/\//);
    expect(src).not.toMatch(/^javascript:/i);
    expect(src).not.toMatch(/^data:/i);
  }
}

function configWithImageUrl(imageUrl: string): HeroBuilderConfig {
  const slide = createDefaultProject().slides[0]!;
  return {
    ...structuredClone(slide.config),
    background: {
      ...structuredClone(slide.config.background),
      mode: "image",
      imageUrl,
      mobileImageUrl: undefined,
    },
  };
}

describe("hero preview UI media guard", () => {
  beforeEach(() => {
    useHeroBuilderStore.getState().importProject(createDefaultProject());
  });

  it("HeroPreview never renders rejected URLs in stage img", () => {
    const { container } = render(
      <HeroPreview config={configWithImageUrl("javascript:alert(1)")} lockDrag />,
    );
    assertNoRejectedUrlsInImgs(container, ["javascript:alert"]);
    const img = container.querySelector("img");
    if (img) {
      expect(img.getAttribute("src")).toMatch(/^https:\/\/www\.karzartools\.com\//);
    } else {
      expect(container.querySelector('[data-testid="hero-preview-image-placeholder"]')).toBeTruthy();
    }
  });

  it("HeroPreview uses safe fallback for protocol-relative art", () => {
    const { container } = render(
      <HeroPreview config={configWithImageUrl("//evil.example/image.webp")} lockDrag />,
    );
    assertNoRejectedUrlsInImgs(container, ["evil.example"]);
    expect(unsafeSrcs(container).every((s) => !s.includes("evil.example"))).toBe(true);
  });

  it("HeroSlidePicker never renders rejected URLs in slide thumbnails", () => {
    const project = createDefaultProject();
    const slide = project.slides[0]!;
    slide.config.background.mode = "image";
    slide.config.background.imageUrl = "//evil.example/image.webp";
    useHeroBuilderStore.getState().importProject(project);

    const { container } = render(<HeroSlidePicker onEnter={() => {}} />);
    assertNoRejectedUrlsInImgs(container, ["evil.example"]);
    expect(container.querySelector('[data-testid="hero-slide-picker-image-placeholder"]')).toBeTruthy();
  });
});
