import { describe, expect, it, vi } from "vitest";

import { loadHeroPublishedSummary } from "./hero-published-api";

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    get: vi.fn(),
  },
}));

vi.mock("@/config/env", () => ({
  env: { USE_MOCK: false, API_BASE_URL: "http://test" },
}));

describe("loadHeroPublishedSummary", () => {
  it("maps published pointer without exposing full revision id", async () => {
    const { apiClient } = await import("@/lib/api-client");
    vi.mocked(apiClient.get).mockResolvedValueOnce({
      data: {
        revision_id: "207a6fce-aaaa-bbbb-cccc-dddddddddddd",
        etag: "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674",
        profile: "reborn-5@v1",
        schema_version: 1,
        published_at: "2026-10-21T09:18:00.000Z",
        pack_sha256: "1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674",
        pack: { slides: [{ isActive: true }, { isActive: true }, { isActive: false }] },
      },
      headers: {},
    });
    const summary = await loadHeroPublishedSummary();
    expect(summary).not.toBeNull();
    expect(summary!.revisionShort).toBe("207a6fce…dddd");
    expect(summary!.activeSlideCount).toBe(2);
    expect(summary!.slideCount).toBe(3);
    expect(summary!.revisionId).toBe("207a6fce-aaaa-bbbb-cccc-dddddddddddd");
  });
});
