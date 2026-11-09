import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import { fetchHeroDesignPack, parseDesignedHeroPack } from "@/features/home/hero-design";
import { heroDesignKeys } from "@/features/home/hero-design-keys";
import { readFileSync } from "node:fs";
import path from "node:path";

const publishedPath = path.join(process.cwd(), "public", "hero-design.json");

function pack() {
  return parseDesignedHeroPack(
    JSON.parse(readFileSync(publishedPath, "utf8")) as unknown,
  )!;
}

describe("fetchHeroDesignPack (BFF fail-closed)", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reads same-origin BFF on static 200", async () => {
    const p = pack();
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          source: "static",
          etag: "etag-static",
          readStatus: "ok",
          pack: JSON.parse(readFileSync(publishedPath, "utf8")),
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
    expect(result.readStatus).toBe("ok");
    expect(result.pack?.slides.length).toBe(p.slides.length);
  });

  it("accepts stale pack only when BFF returns stale_verified_cache on 200", async () => {
    const p = pack();
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          source: "api",
          etag: "etag-1",
          readStatus: "stale_verified_cache",
          staleCache: true,
          staleCacheAgeMs: 1200,
          pack: JSON.parse(readFileSync(publishedPath, "utf8")),
        }),
        { status: 200, headers: { "X-Hero-Design-Source": "api" } },
      ),
    );

    const result = await fetchHeroDesignPack();
    expect(result.readStatus).toBe("stale_verified_cache");
    expect(result.staleCache).toBe(true);
    expect(result.pack).not.toBeNull();
  });

  it("does not reuse browser stale meta on BFF 503", async () => {
    fetchMock.mockResolvedValueOnce(new Response("down", { status: 503 }));

    const result = await fetchHeroDesignPack({
      fallbackPack: pack(),
      fallbackMeta: {
        source: "api",
        etag: "e1",
        revisionId: "rev-1",
        staleCache: true,
      },
    });

    expect(result.source).toBe("api");
    expect(result.pack).toBeNull();
    expect(result.staleCache).not.toBe(true);
    expect(result.readStatus).toBe("unavailable");
  });

  it("does not reuse browser pack on network failure", async () => {
    fetchMock.mockRejectedValueOnce(new Error("offline"));

    const result = await fetchHeroDesignPack({
      fallbackPack: pack(),
      fallbackMeta: { source: "api", staleCache: true, etag: "e1" },
    });

    expect(result.pack).toBeNull();
    expect(result.readStatus).toBe("error");
    expect(result.apiErrorStatus).toBe(0);
  });

  it("preserves pack on 304 only when ETag matches cached ETag", async () => {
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
      fallbackPack: pack(),
      fallbackMeta: { source: "api", etag: "etag-1", revisionId: "rev-1" },
    });

    expect(result.notModified).toBe(true);
    expect(result.pack).not.toBeNull();
  });

  it("retries without If-None-Match when 304 ETag mismatches", async () => {
    const body = JSON.parse(readFileSync(publishedPath, "utf8"));
    fetchMock
      .mockResolvedValueOnce(
        new Response(null, {
          status: 304,
          headers: { ETag: '"etag-new"', "X-Hero-Design-Source": "api" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            source: "api",
            etag: "etag-new",
            revisionId: "rev-r1",
            readStatus: "ok",
            pack: body,
          }),
          { status: 200, headers: { "X-Hero-Design-Source": "api" } },
        ),
      );

    const result = await fetchHeroDesignPack({
      etag: "etag-old",
      fallbackPack: pack(),
      fallbackMeta: { source: "api", etag: "etag-old" },
    });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const retryHeaders = fetchMock.mock.calls[1]?.[1]?.headers as HeadersInit;
    const retryRecord =
      retryHeaders instanceof Headers
        ? retryHeaders.get("If-None-Match")
        : (retryHeaders as Record<string, string>)?.["If-None-Match"];
    expect(retryRecord).toBeFalsy();
    expect(result.revisionId).toBe("rev-r1");
    expect(result.pack).not.toBeNull();
  });

  it("404 BFF response clears client pack (no browser stale reuse)", async () => {
    fetchMock.mockResolvedValueOnce(new Response("missing", { status: 404 }));

    const result = await fetchHeroDesignPack({
      fallbackPack: pack(),
      fallbackMeta: {
        source: "api",
        etag: "e1",
        staleCache: true,
        readStatus: "stale_verified_cache",
      },
    });

    expect(result.pack).toBeNull();
    expect(result.readStatus).toBe("unavailable");
  });
});

describe("React Query session R0 → R1", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("updates revision in one active query bucket", async () => {
    const body = JSON.parse(readFileSync(publishedPath, "utf8"));
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            source: "api",
            revisionId: "rev-r0",
            etag: "e0",
            readStatus: "ok",
            pack: body,
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            source: "api",
            revisionId: "rev-r1",
            etag: "e1",
            readStatus: "ok",
            pack: body,
          }),
          { status: 200 },
        ),
      );

    const client = new QueryClient();
    const r0 = await client.fetchQuery({
      queryKey: heroDesignKeys.pack("api"),
      queryFn: () => fetchHeroDesignPack(),
    });
    const r1 = await client.fetchQuery({
      queryKey: heroDesignKeys.pack("api"),
      queryFn: () => fetchHeroDesignPack({ etag: r0.etag, fallbackPack: r0.pack ?? undefined, fallbackMeta: r0 }),
    });

    expect(r0.revisionId).toBe("rev-r0");
    expect(r1.revisionId).toBe("rev-r1");
    expect(client.getQueryData(heroDesignKeys.pack("api"))).toMatchObject({
      revisionId: "rev-r1",
    });
  });
});
