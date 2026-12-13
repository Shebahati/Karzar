// @vitest-environment node
import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";
import { middleware } from "./middleware";
import { createAdminSessionValue } from "./lib/admin-session-token";
import { ADMIN_SESSION_COOKIE } from "./lib/session-cookie";

async function request(path: string, role: "super_admin" | "catalog_manager") {
  const value = await createAdminSessionValue({ id: 8, role });
  return new NextRequest("https://admin.test" + path, { headers: { cookie: ADMIN_SESSION_COOKIE + "=" + value } });
}

describe("edge role boundary", () => {
  it.each(["/orders", "/finance", "/abandoned-carts", "/catalog-workspace/categories", "/catalog-workspace/knowledge"])("redirects catalog role from %s", async (path) => {
    const response = await middleware(await request(path, "catalog_manager"));
    expect(response.headers.get("location")).toBe("https://admin.test/catalog-workspace");
  });
  it("denies internal publication API without redirecting", async () => {
    const response = await middleware(await request("/api/home-layout/publish", "catalog_manager"));
    expect(response.status).toBe(403);
  });
  it("allows superadmin dashboard and restricted workspace", async () => {
    for (const [path, role] of [["/orders", "super_admin"], ["/catalog-workspace/products/1", "catalog_manager"], ["/catalog-workspace/articles", "catalog_manager"]] as const) {
      expect((await middleware(await request(path, role))).headers.get("location")).toBeNull();
    }
  });
  it("redirects missing or untrusted cookie to login", async () => {
    const response = await middleware(new NextRequest("https://admin.test/orders", { headers: { cookie: ADMIN_SESSION_COOKIE + "=1" } }));
    expect(response.headers.get("location")).toBe("https://admin.test/login?next=%2Forders");
  });
});
