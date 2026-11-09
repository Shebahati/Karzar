import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

import * as publicationApi from "./hero-publication-api";
import { useHeroServerValidation } from "./use-hero-server-validation";

vi.mock("./hero-publication-api", () => ({
  validateHeroPack: vi.fn(),
}));

describe("useHeroServerValidation", () => {
  beforeEach(() => {
    vi.mocked(publicationApi.validateHeroPack).mockReset();
  });

  it("stays idle when packJson is null", async () => {
    const { result } = renderHook(() => useHeroServerValidation(null, true));
    expect(result.current.state.status).toBe("idle");
  });

  it("marks stale when pack json changes before response", async () => {
    let resolveValidate!: (v: { valid: boolean; errors: [] }) => void;
    vi.mocked(publicationApi.validateHeroPack).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveValidate = resolve;
        }),
    );
    const { result, rerender } = renderHook(
      ({ json }) => useHeroServerValidation(json, true),
      { initialProps: { json: '{"slides":[]}' } },
    );
    await waitFor(() => expect(result.current.state.status).toBe("checking"));
    rerender({ json: '{"slides":[{"id":"x"}]}' });
    resolveValidate({ valid: true, errors: [] });
    await waitFor(() => expect(result.current.state.status).toBe("stale"));
  });
});
