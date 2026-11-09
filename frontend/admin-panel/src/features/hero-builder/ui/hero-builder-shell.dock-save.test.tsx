import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { createDefaultProject, useHeroBuilderStore } from "@/entities/hero";

import { HeroBuilderShell } from "./hero-builder-shell";

vi.mock("@/config/env", () => ({
  env: { USE_MOCK: true, API_BASE_URL: "http://test", MOCK_LATENCY_MS: 0 },
}));

vi.mock("@/features/catalog/queries", () => ({
  useCategories: () => ({ data: [], isLoading: false }),
  useVerifyPin: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

vi.mock("../lib/reborn-five-contract", () => ({
  isServerRebornFiveDraftMode: () => true,
  isCanonicalRebornSlideId: () => true,
  isCanonicalRebornDockKey: () => true,
  REBORN_FIVE_CONTRACT_HINT_FA: "contract",
}));

describe("HeroBuilderShell dock mode", () => {
  beforeEach(() => {
    useHeroBuilderStore.getState().importProject(createDefaultProject());
  });

  it("keeps save draft control visible in dock workspace", () => {
    render(<HeroBuilderShell />);
    fireEvent.click(screen.getByRole("button", { name: /مدیریت داک پاور/ }));
    const saveButtons = screen.getAllByTestId("hero-studio-save-draft");
    expect(saveButtons.length).toBeGreaterThanOrEqual(1);
    expect(saveButtons[0]).toBeDefined();
    expect((screen.getByTestId("hero-studio-publish-disabled") as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(screen.getByTestId("hero-studio-toolbar")).toBeDefined();
  });
});
