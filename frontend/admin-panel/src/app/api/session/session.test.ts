// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { POST } from "./route";
import { readStaffSession } from "@/lib/admin-session-token";
import { ADMIN_SESSION_COOKIE } from "@/lib/session-cookie";

afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); });
function request() {
  return new Request("https://admin.test/api/session", { method: "POST", headers: { Authorization: "Bearer test", "x-role": "super_admin" } });
}

describe("staff cookie bootstrap", () => {
  it("signs actual API identity, not caller role headers", async () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ id: 9, role: "catalog_manager", is_active: true })));
    const response = await POST(request());
    expect(response.status).toBe(200);
    expect(await readStaffSession(response.cookies.get(ADMIN_SESSION_COOKIE)?.value)).toEqual({ id: 9, role: "catalog_manager" });
  });
  it.each([{ id: 9, role: "b2c_customer", is_active: true }, { id: 9, role: "catalog_manager", is_active: false }, { id: 9, role: "super_admin", is_active: "true" }])("does not sign unauthorized identities", async (identity) => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(identity)));
    const response = await POST(request());
    expect(response.status).toBe(403);
    expect(response.cookies.get(ADMIN_SESSION_COOKIE)).toBeUndefined();
  });
});
