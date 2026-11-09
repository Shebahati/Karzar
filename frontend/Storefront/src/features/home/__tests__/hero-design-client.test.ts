import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fetchHeroDesignPack, parseDesignedHeroPack } from "@/features/home/hero-design";
import { readFileSync } from "node:fs";
import path from "node:path";

const publishedPath = path.join(process.cwd(), "public", "hero-design.json");

describe("fetchHeroDesignPack (BFF)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reads same-origin BFF instead of static json path", async () => {
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    const pack = parseDesignedHeroPack(packBody)!;
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          source: "static",
          etag: "etag-static",
          readStatus: "ok",
          pack: packBody,
        }),
        {
          status: 200,
          headers: {
            ETag: '"etag-static"',
            "X-Hero-Design-Source": "static",
            "X-Hero-Read-Status": "ok",
          },
        },
      ),
    );

    const result = await fetchHeroDesignPack();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/storefront/hero-design",
      expect.objectContaining({ cache: "no-store" }),
    );
    expect(result.source).toBe("static");
    expect(result.readStatus).toBe("ok");
    expect(result.pack?.slides.length).toBe(pack.slides.length);
  });

  it("preserves pack on 304 using fallback", async () => {
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    const pack = parseDesignedHeroPack(packBody)!;
    fetchMock.mockResolvedValueOnce(
      new Response(null, {
        status: 304,
        headers: {
          ETag: '"etag-1"',
          "X-Hero-Design-Source": "api",
          "X-Hero-Read-Status": "not_modified",
        },
      }),
    );

    const result = await fetchHeroDesignPack({
      etag: "etag-1",
      fallbackPack: pack,
      fallbackMeta: { source: "api", etag: "etag-1", revisionId: "rev-1" },
    });

    expect(result.notModified).toBe(true);
    expect(result.pack).toBe(pack);
    expect(result.source).toBe("api");
  });

  it("does not swap to static when API BFF errors without stale meta", async () => {
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    const pack = parseDesignedHeroPack(packBody)!;
    fetchMock.mockResolvedValueOnce(new Response("fail", { status: 503 }));

    const result = await fetchHeroDesignPack({
      fallbackPack: pack,
      fallbackMeta: { source: "api", etag: "e1", revisionId: "rev-1" },
    });

    expect(result.source).toBe("api");
    expect(result.pack).toBeNull();
    expect(result.readStatus).toBe("unavailable");
  });
});
