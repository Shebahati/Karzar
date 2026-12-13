// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { createAdminSessionValue } from "@/lib/admin-session-token";
import { ADMIN_SESSION_COOKIE } from "@/lib/session-cookie";
import { GET as getHome, POST as postHome } from "./route";
import { GET as getHero, POST as postHero } from "../../hero-design/publish/route";

const origin = "https://admin.test";
const apiBase = "https://api.test/api/v1";

async function request(
  route: "home-layout" | "hero-design",
  method: "GET" | "POST",
  role: "super_admin" | "catalog_manager" = "super_admin",
  authorization: string | null = "Bearer live-token",
) {
  const cookie = await createAdminSessionValue({ id: 8, role });
  const headers = new Headers({
    cookie: ADMIN_SESSION_COOKIE + "=" + cookie,
    origin,
    "content-type": "application/json",
  });
  if (authorization) headers.set("authorization", authorization);
  return new NextRequest(`${origin}/api/${route}/publish`, {
    method,
    headers,
    ...(method === "POST" ? { body: "{}" } : {}),
  });
}

const routes = [
  ["home-layout", "GET", getHome],
  ["home-layout", "POST", postHome],
  ["hero-design", "GET", getHero],
  ["hero-design", "POST", postHero],
] as const;

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", apiBase);
  vi.stubEnv("HERO_LEGACY_FILE_PUBLISH", "1");
  vi.stubEnv("HOME_LAYOUT_SHARED_DIR", "not-an-absolute-path");
  vi.stubEnv("HOME_LAYOUT_VERIFY_URL", "");
  vi.stubEnv("HOME_LAYOUT_ADMIN_ORIGIN", origin);
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("internal file actions require current super-admin authorization", () => {
  it.each(routes)("blocks staff cookie and missing bearer: %s %s", async (route, method, handler) => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    expect((await handler(await request(route, method, "catalog_manager"))).status).toBe(401);
    expect((await handler(await request(route, method, "super_admin", null))).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each(routes)("rejects revoked or changed backend identity: %s %s", async (route, method, handler) => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    for (const upstream of [
      new Response(null, { status: 401 }),
      Response.json({ id: 8, role: "catalog_manager", is_active: true }),
      Response.json({ id: 8, role: "super_admin", is_active: false }),
      Response.json({ id: 9, role: "super_admin", is_active: true }),
      Response.json({ id: 8, role: "super_admin" }),
    ]) {
      fetchMock.mockResolvedValueOnce(upstream);
      expect((await handler(await request(route, method))).status).toBe(401);
    }
    fetchMock.mockRejectedValueOnce(new Error("network unavailable"));
    expect((await handler(await request(route, method))).status).toBe(401);
    expect(fetchMock).toHaveBeenLastCalledWith(apiBase + "/auth/me", expect.objectContaining({
      headers: { Authorization: "Bearer live-token", Accept: "application/json" },
      cache: "no-store",
      redirect: "error",
    }));
  });

  it("allows matching live admin to reach route validation, without writing files", async () => {
    const fetchMock = vi.fn().mockImplementation(async () =>
      Response.json({ id: 8, role: "super_admin", is_active: true }));
    vi.stubGlobal("fetch", fetchMock);
    // Invalid configuration and payload deliberately keep both routes read/write safe.
    expect((await getHome(await request("home-layout", "GET"))).status).toBe(503);
    expect((await postHome(await request("home-layout", "POST"))).status).toBe(503);
    expect((await postHero(await request("hero-design", "POST"))).status).toBe(400);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("never permits publication solely on a local mock cookie", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "true");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    // A local mock is permitted to read preview data, not publish anything.
    expect((await getHome(await request("home-layout", "GET", "super_admin", null))).status).toBe(503);
    expect((await postHome(await request("home-layout", "POST", "super_admin", null))).status).toBe(401);
    expect((await postHero(await request("hero-design", "POST", "super_admin", null))).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
