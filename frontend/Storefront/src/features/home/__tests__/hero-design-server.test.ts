import { readFileSync } from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { parseDesignedHeroPack } from "@/features/home/hero-design";
import {
  fetchHeroDesignPackFromApi,
  peekHeroDesignFetchDiagnosticForStaging,
  readPublishedHeroDesignPack,
  resetHeroDesignApiCacheForTests,
  resolveHeroDesignApiBaseUrl,
} from "@/features/home/hero-design-server";
import { VERIFIED_API_HERO_CACHE_MAX_AGE_MS } from "@/features/home/hero-design-source";

const publishedPath = path.join(process.cwd(), "public", "hero-design.json");

describe("hero-design-server", () => {
  const fetchMock = vi.fn();
  const previousApiRead = process.env.HERO_STOREFRONT_API_READ;

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    delete process.env.HERO_STOREFRONT_API_READ;
    resetHeroDesignApiCacheForTests();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    if (previousApiRead === undefined) {
      delete process.env.HERO_STOREFRONT_API_READ;
    } else {
      process.env.HERO_STOREFRONT_API_READ = previousApiRead;
    }
  });

  it("readPublishedHeroDesignPack uses file only when HERO_STOREFRONT_API_READ is off", async () => {
    const onDisk = parseDesignedHeroPack(
      JSON.parse(readFileSync(publishedPath, "utf8")) as unknown,
    );

    const result = await readPublishedHeroDesignPack();

    expect(fetchMock).not.toHaveBeenCalled();
    expect(result.source).toBe("static");
    expect(result.pack?.slides.length).toBe(onDisk?.slides.length);
    expect(result.etag).toMatch(/^[a-f0-9]{64}$/);
    expect(result.loadedAtMs).not.toBeNull();
    expect(result.readStatus).toBe("ok");
  });

  it("resolveHeroDesignApiBaseUrl uses runtime hero env, not NEXT_PUBLIC", () => {
    delete process.env.HERO_DESIGN_API_URL;
    delete process.env.KARZAR_API_BASE_URL;
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:8000/api/v1");

    const resolved = resolveHeroDesignApiBaseUrl();
    expect(resolved.baseUrl).toBe("https://api.karzartools.com/api/v1");
    expect(resolved.source).toBe("production_default");

    process.env.HERO_DESIGN_API_URL = "http://127.0.0.1:8000/api/v1";
    const local = resolveHeroDesignApiBaseUrl();
    expect(local.baseUrl).toBe("http://127.0.0.1:8000/api/v1");
    expect(local.source).toBe("hero_design_api_url");
  });

  it("API mode targets production default upstream when hero env unset", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    delete process.env.HERO_DESIGN_API_URL;
    delete process.env.KARZAR_API_BASE_URL;
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:8000/api/v1");
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          revision_id: "rev-prod",
          etag: "etag-prod",
          pack: packBody,
        }),
        { status: 200, headers: { ETag: '"etag-prod"' } },
      ),
    );

    await readPublishedHeroDesignPack();

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.karzartools.com/api/v1/storefront/hero-design",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("records staging fetch diagnostic on transport failure", async () => {
    process.env.HERO_DESIGN_FETCH_DIAGNOSTICS = "1";
    const err = Object.assign(new Error("connect ECONNREFUSED"), {
      code: "ECONNREFUSED",
    });
    fetchMock.mockRejectedValueOnce(err);

    const result = await fetchHeroDesignPackFromApi(
      "http://127.0.0.1:8000/api/v1",
      undefined,
      8000,
      "hero_design_api_url",
    );
    expect(result.ok).toBe(false);
    expect(result.status).toBe(0);

    const diag = peekHeroDesignFetchDiagnosticForStaging();
    expect(diag?.kind).toBe("connection");
    expect(diag?.baseUrlSource).toBe("hero_design_api_url");
    delete process.env.HERO_DESIGN_FETCH_DIAGNOSTICS;
  });

  it("fetchHeroDesignPackFromApi parses revision-aware payload", async () => {
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          revision_id: "00000000-0000-4000-8000-000000000001",
          etag: "abc123",
          pack_sha256: "abc123",
          pack: packBody,
        }),
        {
          status: 200,
          headers: { ETag: '"abc123"' },
        },
      ),
    );

    const api = await fetchHeroDesignPackFromApi(
      "http://127.0.0.1:8000/api/v1",
    );

    expect(api.ok).toBe(true);
    expect(api.revisionId).toBe("00000000-0000-4000-8000-000000000001");
    expect(api.etag).toBe("abc123");
    expect(api.pack?.slides.length).toBeGreaterThan(0);
  });

  it("304 without local cache triggers unconditional fetch", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;

    fetchMock
      .mockResolvedValueOnce(
        new Response(null, { status: 304, headers: { ETag: '"etag-1"' } }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-1",
            etag: "etag-1",
            pack_sha256: "etag-1",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-1"' } },
        ),
      );

    const result = await readPublishedHeroDesignPack();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(result.pack).not.toBeNull();
    expect(result.readStatus).toBe("ok");
  });

  it("API mode does not fall back to static json on 500", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    fetchMock.mockResolvedValueOnce(new Response("err", { status: 500 }));

    const result = await readPublishedHeroDesignPack();

    expect(result.source).toBe("api");
    expect(result.pack).toBeNull();
    expect(result.readStatus).toBe("error");
    expect(result.apiErrorStatus).toBe(500);
  });

  it("returns stale verified cache only for transient 5xx within TTL", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-1",
            etag: "etag-1",
            pack_sha256: "etag-1",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-1"' } },
        ),
      )
      .mockResolvedValueOnce(new Response("down", { status: 503 }));

    const first = await readPublishedHeroDesignPack();
    expect(first.readStatus).toBe("ok");

    const second = await readPublishedHeroDesignPack();
    expect(second.readStatus).toBe("stale_verified_cache");
    expect(second.staleCache).toBe(true);
    expect(second.pack).toEqual(first.pack);
  });

  it("does not reuse stale cache after permanent 404", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-1",
            etag: "etag-1",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-1"' } },
        ),
      )
      .mockResolvedValueOnce(new Response("missing", { status: 404 }));

    await readPublishedHeroDesignPack();
    const after = await readPublishedHeroDesignPack();
    expect(after.pack).toBeNull();
    expect(after.readStatus).toBe("unavailable");
  });

  it("does not reuse stale cache after TTL elapsed", async () => {
    vi.useFakeTimers();
    process.env.HERO_STOREFRONT_API_READ = "1";
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-1",
            etag: "etag-1",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-1"' } },
        ),
      )
      .mockResolvedValueOnce(new Response("down", { status: 503 }));

    await readPublishedHeroDesignPack();
    vi.advanceTimersByTime(VERIFIED_API_HERO_CACHE_MAX_AGE_MS + 1);
    fetchMock.mockResolvedValueOnce(new Response("down", { status: 503 }));

    const stale = await readPublishedHeroDesignPack();
    expect(stale.pack).toBeNull();
    expect(stale.readStatus).toBe("error");
  });

  it("advances revision R0 to R1 on unconditional 200", async () => {
    process.env.HERO_STOREFRONT_API_READ = "1";
    const packBody = JSON.parse(readFileSync(publishedPath, "utf8")) as unknown;
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-r0",
            etag: "etag-r0",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-r0"' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            revision_id: "rev-r1",
            etag: "etag-r1",
            pack: packBody,
          }),
          { status: 200, headers: { ETag: '"etag-r1"' } },
        ),
      );

    const r0 = await readPublishedHeroDesignPack();
    expect(r0.revisionId).toBe("rev-r0");

    resetHeroDesignApiCacheForTests();
    fetchMock.mockReset();
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          revision_id: "rev-r1",
          etag: "etag-r1",
          pack: packBody,
        }),
        { status: 200, headers: { ETag: '"etag-r1"' } },
      ),
    );
    const r1 = await readPublishedHeroDesignPack();
    expect(r1.revisionId).toBe("rev-r1");
  });
});
