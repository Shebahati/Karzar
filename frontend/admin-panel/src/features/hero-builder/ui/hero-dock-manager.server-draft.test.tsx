import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { createDefaultProject, useHeroBuilderStore } from "@/entities/hero";

import { HeroDockManager } from "./hero-dock-manager";

const publishHeroPack = vi.fn();

vi.mock("@/features/catalog/queries", () => ({
  useCategories: () => ({
    data: [{ id: 99, name: "L1 Cat", parent_id: null }],
    isLoading: false,
  }),
}));

vi.mock("../lib/publish-hero", () => ({
  publishHeroPack: (...args: unknown[]) => publishHeroPack(...args),
}));

vi.mock("../lib/reborn-five-contract", () => ({
  isServerRebornFiveDraftMode: () => true,
  isCanonicalRebornDockKey: (key: string) =>
    ["discounts", "metrology", "inserts", "endmills", "industrial-machines"].includes(key),
  REBORN_FIVE_CONTRACT_HINT_FA: "contract-locked",
}));

function seedRebornDockProject() {
  const project = createDefaultProject();
  project.categoryDock = {
    categories: [
      {
        key: "discounts",
        name: "تخفیف",
        icon: "/category-icons/takhfif.png",
        featuredOrder: 0,
        special: true,
        productCount: 0,
        heroImage: "",
        subtitle: "",
        ctaLabel: "",
        slugHint: "",
      },
      {
        key: "extra-l1",
        name: "Extra",
        icon: "/category-icons/extra.png",
        featuredOrder: null,
        productCount: 0,
        heroImage: "",
        subtitle: "",
        ctaLabel: "",
        slugHint: "",
      },
    ],
  };
  useHeroBuilderStore.getState().importServerDraft(project);
}

describe("HeroDockManager server-draft safety", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    seedRebornDockProject();
    global.fetch = vi.fn();
  });

  it("does not auto-sync categories from L1 on mount", async () => {
    const syncSpy = vi.spyOn(useHeroBuilderStore.getState(), "syncCategoryDockFromRoots");
    render(<HeroDockManager onBack={() => undefined} />);
    await waitFor(() => {
      expect(syncSpy).not.toHaveBeenCalled();
    });
  });

  it("does not hydrate dock from legacy publish route on mount", async () => {
    render(<HeroDockManager onBack={() => undefined} />);
    await waitFor(() => {
      expect(global.fetch).not.toHaveBeenCalled();
    });
  });

  it("blocks legacy publish from dock manager", async () => {
    render(<HeroDockManager onBack={() => undefined} />);
    const publishBtn = screen.getAllByRole("button", { name: "انتشار روی سایت" })[0];
    expect((publishBtn as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(publishBtn);
    expect(publishHeroPack).not.toHaveBeenCalled();
  });

  it("blocks structural dock sync actions", async () => {
    const syncSpy = vi.spyOn(useHeroBuilderStore.getState(), "syncCategoryDockFromRoots");
    render(<HeroDockManager onBack={() => undefined} />);
    fireEvent.click(screen.getAllByRole("button", { name: "همگام با دیتابیس" })[0]);
    fireEvent.click(screen.getAllByRole("button", { name: "ساخت اسلاید از پاورها" })[0]);
    expect(syncSpy).not.toHaveBeenCalled();
  });

  it("does not remove canonical orb from menu", async () => {
    const removeSpy = vi.spyOn(useHeroBuilderStore.getState(), "removeOrbFromDock");
    render(<HeroDockManager onBack={() => undefined} />);
    const discountsRow = screen.getAllByText("تخفیف")[0].closest("div.flex.items-center");
    expect(discountsRow).toBeTruthy();
    const removeInRow = discountsRow!.querySelector('button[aria-label="حذف از منو"]');
    expect(removeInRow).toBeNull();
    fireEvent.click(screen.getAllByLabelText("حذف از منو")[0]);
    expect(removeSpy).toHaveBeenCalledWith("extra-l1");
    removeSpy.mockClear();
    const setFeaturedSpy = vi.spyOn(useHeroBuilderStore.getState(), "setOrbFeaturedOrder");
    fireEvent.click(screen.getAllByRole("button", { name: /پاور 1/ })[0]);
    expect(setFeaturedSpy).not.toHaveBeenCalled();
  });
});
