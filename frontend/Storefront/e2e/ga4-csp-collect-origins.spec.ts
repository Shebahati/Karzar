/**
 * R69: enforce the real HTTP Content-Security-Policy contract.
 * These tests do NOT claim that GA4 receives events; they ensure the
 * two observed /g/collect origins can pass connect-src while the
 * remaining browser security boundaries stay intact.
 */
import { expect, test } from "@playwright/test";

function sourcesFor(header: string, directive: string): string[] {
  for (const part of header.split(";")) {
    const tokens = part.trim().split(/\s+/).filter(Boolean);
    if (tokens[0] === directive) return tokens.slice(1);
  }
  return [];
}

test.describe("R69 GA4 collection CSP (real HTTP headers)", () => {
  for (const path of ["/", "/catalog", "/contact"]) {
    test(`connect-src allows precisely observed GA4 origins on ${path}`, async ({ request }) => {
      const response = await request.get(path);
      expect(response.status()).toBe(200);
      const csp = response.headers()["content-security-policy"];
      expect(csp).toBeTruthy();
      const allowed = sourcesFor(csp!, "connect-src");

      expect(allowed).toEqual(expect.arrayContaining([
        "'self'",
        "https://analytics.google.com",
        "https://www.google.com",
        "https://*.analytics.google.com",
        "https://www.google-analytics.com",
        "https://*.google-analytics.com",
      ]));
      expect(new Set(allowed).size).toBe(allowed.length);
      expect(allowed).not.toContain("https://*.google.com");
      expect(allowed).not.toContain("*");
      expect(allowed).not.toContain("https:");
      expect(allowed).not.toContain("http:");
      expect(allowed).not.toContain("data:");

      expect(sourcesFor(csp!, "default-src")).toEqual(["'self'"]);
      expect(sourcesFor(csp!, "frame-ancestors")).toEqual(["'none'"]);
      expect(sourcesFor(csp!, "base-uri")).toEqual(["'self'"]);
      expect(sourcesFor(csp!, "form-action")).toEqual(["'self'"]);
      expect(sourcesFor(csp!, "script-src")).toContain("'strict-dynamic'");
      expect(sourcesFor(csp!, "script-src")).not.toContain("'unsafe-inline'");
      expect(sourcesFor(csp!, "script-src").some((s) => /^'nonce-[^']+'$/.test(s))).toBe(true);
      expect(response.headers()["x-frame-options"]).toBe("DENY");
      expect(response.headers()["x-content-type-options"]).toBe("nosniff");

      const frames = sourcesFor(csp!, "frame-src");
      expect(frames).toContain("https://www.googletagmanager.com");
      if (path === "/contact") {
        expect(frames).toContain("https://neshan.org");
        expect(frames).toContain("https://*.neshan.org");
      } else {
        expect(frames).not.toContain("https://neshan.org");
        expect(frames).not.toContain("https://*.neshan.org");
      }
    });
  }
});
