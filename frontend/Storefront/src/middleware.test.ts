import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { middleware } from "./middleware";

/** Request headers forwarded by `NextResponse.next({ request: { headers } })`. */
function middlewareRequestHeader(
  res: Response,
  name: string,
): string | null {
  return res.headers.get(`x-middleware-request-${name.toLowerCase()}`);
}

function scriptSrcDirective(csp: string): string {
  return csp.match(/script-src ([^;]+)/)?.[1] ?? "";
}

describe("numeric product HTTP 301 (middleware)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("issues 301 to an encode-once slug Location", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "https://api.karzartools.com/api/v1");
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({ slug: "مدل-ast-cor305p" }),
    }));
    vi.stubGlobal("fetch", fetchMock);

    const res = await middleware(
      new NextRequest("https://www.karzartools.com/product/6587"),
    );

    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(
      `https://www.karzartools.com/product/${encodeURIComponent("مدل-ast-cor305p")}`,
    );
    expect(res.headers.get("content-security-policy")).toContain("'strict-dynamic'");
    expect(middlewareRequestHeader(res, "content-security-policy")).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.karzartools.com/api/v1/products/6587",
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("preserves query string on numeric 301", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({ slug: "slug-with-query" }),
      })),
    );

    const res = await middleware(
      new NextRequest("https://www.karzartools.com/product/99?utm_source=test"),
    );

    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(
      "https://www.karzartools.com/product/slug-with-query?utm_source=test",
    );
  });

  it("does not look up or redirect slug PDPs", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const res = await middleware(
      new NextRequest(
        `https://www.karzartools.com/product/${encodeURIComponent("مدل-ast-cor305p")}`,
      ),
    );

    expect(res.status).toBeLessThan(300);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("falls through when the product has no slug", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({ slug: null }),
      })),
    );

    const res = await middleware(
      new NextRequest("https://www.karzartools.com/product/6587"),
    );
    expect(res.status).toBeLessThan(300);
  });

  it("issues 301 from mock catalog without calling the live API", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const res = await middleware(
      new NextRequest("https://www.karzartools.com/product/1"),
    );

    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(
      "https://www.karzartools.com/product/bsh-gsb-13re",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not redirect a missing numeric id in mock mode", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    const res = await middleware(
      new NextRequest("https://www.karzartools.com/product/999999999"),
    );
    expect(res.status).toBeLessThan(300);
  });

  it("passes through canonical category hub paths", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    const res = await middleware(
      new NextRequest("https://www.karzartools.com/categories/andaze-daghigh"),
    );
    expect(res.status).toBeLessThan(300);
  });
});

describe("CSP nonce request/response propagation", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("forwards matching nonce CSP on pass-through request and response", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    const res = await middleware(
      new NextRequest("https://www.karzartools.com/"),
    );

    expect(res.status).toBeLessThan(300);

    const nonce = middlewareRequestHeader(res, "x-nonce");
    const requestCsp = middlewareRequestHeader(res, "content-security-policy");
    const responseCsp = res.headers.get("content-security-policy");

    expect(nonce).toBeTruthy();
    expect(requestCsp).toBeTruthy();
    expect(responseCsp).toBeTruthy();
    expect(requestCsp).toBe(responseCsp);
    expect(requestCsp).toContain(`'nonce-${nonce}'`);
    expect(requestCsp).toContain("'self'");
    expect(requestCsp).toContain("'strict-dynamic'");
    expect(requestCsp).toContain("https://www.googletagmanager.com");
    expect(requestCsp).toContain("https://www.google-analytics.com");
    expect(requestCsp).toContain("https://*.google-analytics.com");
    expect(requestCsp).toContain("https://*.analytics.google.com");
    expect(requestCsp).toContain("https://region1.google-analytics.com");
    expect(res.headers.get("x-frame-options")).toBe("DENY");
    expect(res.headers.get("x-content-type-options")).toBe("nosniff");
  });

  it("keeps request and response CSP identical on slug PDP pass-through", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubGlobal("fetch", vi.fn());

    const res = await middleware(
      new NextRequest(
        `https://www.karzartools.com/product/${encodeURIComponent("مدل-ast-cor305p")}`,
      ),
    );

    expect(res.status).toBeLessThan(300);
    expect(middlewareRequestHeader(res, "content-security-policy")).toBe(
      res.headers.get("content-security-policy"),
    );
  });

  it("does not weaken production script-src", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    vi.resetModules();
    const { middleware: productionMiddleware } = await import("./middleware");

    const res = await productionMiddleware(
      new NextRequest("https://www.karzartools.com/"),
    );

    const nonce = middlewareRequestHeader(res, "x-nonce");
    const requestCsp = middlewareRequestHeader(res, "content-security-policy");
    const responseCsp = res.headers.get("content-security-policy");
    const scriptSrc = scriptSrcDirective(requestCsp ?? "");

    expect(requestCsp).toBe(responseCsp);
    expect(scriptSrc).toContain("'self'");
    expect(scriptSrc).toContain(`'nonce-${nonce}'`);
    expect(scriptSrc).toContain("'strict-dynamic'");
    expect(scriptSrc).toContain("https://www.googletagmanager.com");
    expect(scriptSrc.split(/\s+/)).not.toContain("*");
    expect(scriptSrc).not.toContain("'unsafe-inline'");
    expect(scriptSrc).not.toContain("'unsafe-eval'");
  });
});

describe("Contact-only Neshan iframe CSP", () => {
  it.each(["/contact", "/contact/"])(
    "allows the Neshan iframe only on %s, preserving nonce and clickjacking protections",
    async (pathname) => {
      const res = await middleware(
        new NextRequest(`https://www.karzartools.com${pathname}`),
      );
      const csp = res.headers.get("content-security-policy") ?? "";
      const requestCsp = middlewareRequestHeader(
        res,
        "content-security-policy",
      );

      expect(csp).toContain(
        "frame-src https://www.googletagmanager.com https://neshan.org https://*.neshan.org",
      );
      expect(requestCsp).toBe(csp);
      expect(csp).toContain("frame-ancestors 'none'");
      expect(res.headers.get("x-frame-options")).toBe("DENY");
      expect(scriptSrcDirective(csp)).not.toContain("neshan.org");
      expect(csp).toMatch(/'nonce-[^']+'/);
    },
  );

  it.each(["/", "/catalog", "/contact-us"])(
    "does not permit Neshan framing on %s",
    async (pathname) => {
      const res = await middleware(
        new NextRequest(`https://www.karzartools.com${pathname}`),
      );
      const csp = res.headers.get("content-security-policy") ?? "";
      expect(csp).toContain(
        "frame-src https://www.googletagmanager.com;",
      );
      expect(csp).not.toContain("https://neshan.org");
      expect(csp).not.toContain("https://*.neshan.org");
      expect(res.headers.get("x-frame-options")).toBe("DENY");
    },
  );
});

describe("category slug HTTP 301 (middleware)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.doUnmock("@/lib/category-slug-redirect");
    vi.resetModules();
  });

  it("redirects the real multi-spindle alias in one hop with pagination and filters", async () => {
    vi.doUnmock("@/lib/category-slug-redirect");
    vi.resetModules();
    const { middleware: categoryMiddleware } = await import("./middleware");
    const origin = "https://www.karzartools.com";
    const query = "?page=2&sort=price_asc";
    const canonical = `${origin}/categories/${encodeURIComponent("مولتی-اسپیندل")}${query}`;
    const res = await categoryMiddleware(new NextRequest(
      `${origin}/categories/${encodeURIComponent("مولتی-اسپیندل-2")}${query}`,
    ));
    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(canonical);
    const target = await categoryMiddleware(new NextRequest(canonical));
    expect(target.headers.get("location")).toBeNull();
    expect(target.status).toBe(200);
  });

  it("redirects legacy content aliases in live mode", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.resetModules();

    const { middleware: categoryMiddleware } =
      await import("./middleware");

    const origin = "https://www.karzartools.com";
    const query = "?page=2&sort=price_asc";

    const res = await categoryMiddleware(
      new NextRequest(`${origin}/categories/insert${query}`),
    );

    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(
      `${origin}/categories/${encodeURIComponent("اینسرت")}${query}`,
    );
  });

  it.each([
    ["دستگاه-ابزار-تیزکن-عمومی", "دستگاه-ابزار-تیزکن"],
    ["هلیکویل-helicoil-عمومی", "هلی‌کویل-(helicoil)"],
    ["اینسرت-فرز-cnc-عمومی", "اینسرت-فرز-cnc"],
    ["حدیده-عمومی", "حدیده"],
    ["دستگاه-اسپارک-پرتابل-عمومی", "دستگاه-اسپارک-پرتابل"],
    ["دستگاه-دریل-مگنت-عمومی", "دستگاه-دریل-مگنت"],
    ["قلاویز-دستی-عمومی", "قلاویز-دستی"],
    ["مته-مرغک-عمومی", "مته-مرغک"],
    ["مته-کاربایدالماس-عمومی", "مته-کارباید"],
  ])(
    "redirects owner-approved padding-leaf alias %s to %s in one hop and keeps the query",
    async (oldSlug, newSlug) => {
      vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
      vi.resetModules();

      const { middleware: categoryMiddleware } =
        await import("./middleware");

      const origin = "https://www.karzartools.com";
      const query = "?page=2&sort=price_asc";
      const canonical = `${origin}/categories/${encodeURIComponent(newSlug)}${query}`;
      const res = await categoryMiddleware(
        new NextRequest(
          `${origin}/categories/${encodeURIComponent(oldSlug)}${query}`,
        ),
      );

      expect(res.status).toBe(301);
      expect(res.headers.get("location")).toBe(canonical);

      const target = await categoryMiddleware(new NextRequest(canonical));
      expect(target.headers.get("location")).toBeNull();
      expect(target.status).toBe(200);
    },
  );

  it("does not redirect the owner-retained dastgah-sanati exception", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.resetModules();

    const { middleware: categoryMiddleware } =
      await import("./middleware");

    const res = await categoryMiddleware(
      new NextRequest("https://www.karzartools.com/categories/dastgah-sanati"),
    );

    expect(res.status).toBe(200);
    expect(res.headers.get("location")).toBeNull();
  });

  it("preserves legacy Latin fixture slugs in mock mode", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    vi.resetModules();

    const { middleware: categoryMiddleware } =
      await import("./middleware");

    const res = await categoryMiddleware(
      new NextRequest("https://www.karzartools.com/categories/insert"),
    );

    expect(res.status).toBe(200);
    expect(res.headers.get("location")).toBeNull();
  });

  it("preserves mock handling of owner-approved padding-leaf aliases", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    vi.resetModules();

    const { middleware: categoryMiddleware } =
      await import("./middleware");

    const res = await categoryMiddleware(
      new NextRequest(
        `https://www.karzartools.com/categories/${encodeURIComponent("حدیده-عمومی")}`,
      ),
    );

    expect(res.status).toBe(200);
    expect(res.headers.get("location")).toBeNull();
  });

  it("issues 301 to the canonical category hub and keeps query string", async () => {
    vi.resetModules();
    vi.doMock("@/lib/category-slug-redirect", () => ({
      categoryHubPath: (slug: string) => `/categories/${encodeURIComponent(slug)}`,
      resolveStorefrontCategoryRedirect: (slug: string) =>
        slug === "old-cat" ? "new-cat" : null,
    }));
    const { middleware: categoryMiddleware } = await import("./middleware");
    const res = await categoryMiddleware(
      new NextRequest("https://www.karzartools.com/categories/old-cat?q=1"),
    );

    expect(res.status).toBe(301);
    expect(res.headers.get("location")).toBe(
      "https://www.karzartools.com/categories/new-cat?q=1",
    );
    expect(res.headers.get("content-security-policy")).toContain("'strict-dynamic'");
    expect(middlewareRequestHeader(res, "content-security-policy")).toBeNull();
  });
});
