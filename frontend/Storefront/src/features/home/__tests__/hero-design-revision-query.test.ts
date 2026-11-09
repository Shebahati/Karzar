import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fetchHeroDesignPack } from "@/features/home/hero-design";
import { heroDesignKeys } from "@/features/home/hero-design-keys";

const publishedPath = path.join(process.cwd(), "public", "hero-design.json");

describe("hero query revision identity", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("stores R1 payload under stable source key (no stale R0 bucket)", async () => {
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          source: "api",
          revisionId: "rev-r1",
          etag: "etag-r1",
          readStatus: "ok",
          pack: packBody,
        }),
        {
          status: 200,
          headers: {
            ETag: '"etag-r1"',
            "X-Hero-Design-Source": "api",
            "X-Hero-Read-Status": "ok",
          },
        },
      ),
    );

    const client = new QueryClient();
    const r1 = await client.fetchQuery({
      queryKey: heroDesignKeys.pack("api"),
      queryFn: () =>
        fetchHeroDesignPack({
          etag: "etag-r0",
          fallbackMeta: {
            source: "api",
            revisionId: "rev-r0",
            etag: "etag-r0",
          },
        }),
    });

    expect(r1.revisionId).toBe("rev-r1");
    const cached = client.getQueryData(heroDesignKeys.pack("api"));
    expect(cached).toMatchObject({ revisionId: "rev-r1" });
  });
});
