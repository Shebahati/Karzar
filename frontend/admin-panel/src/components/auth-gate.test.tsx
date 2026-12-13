import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { verify, logout, replace, route } = vi.hoisted(() => ({ verify: vi.fn(), logout: vi.fn(), replace: vi.fn(), route: { path: "/" } }));
vi.mock("@/services/auth", () => ({ authService: { assertAdminSession: verify, logout } }));
vi.mock("next/navigation", () => ({ usePathname: () => route.path, useRouter: () => router }));
const router = { replace };
import { AuthGate } from "./auth-gate";

function mount(path: string) {
  route.path = path;
  const client = new QueryClient();
  client.setQueryData(["private-stale"], "old-account");
  render(<QueryClientProvider client={client}><AuthGate><p>Protected shell</p></AuthGate></QueryClientProvider>);
  return client;
}
afterEach(() => { cleanup(); verify.mockReset(); logout.mockReset(); replace.mockReset(); });

describe("staff client route guard", () => {
  it("denies catalog staff in a legacy route before mounting its children", async () => {
    verify.mockResolvedValue({ id: 4, role: "catalog_manager", is_active: true });
    const client = mount("/orders");
    expect(screen.queryByText("Protected shell")).toBeNull();
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/catalog-workspace"));
    expect(screen.queryByText("Protected shell")).toBeNull();
    expect(client.getQueryData(["private-stale"])).toBeUndefined();
  });

  it.each([["catalog_manager", "/catalog-workspace/products"], ["super_admin", "/orders"], ["super_admin", "/catalog-workspace"]])("allows verified %s at %s with a clean cache", async (role, path) => {
    verify.mockResolvedValue({ id: 4, role, is_active: true });
    const client = mount(path);
    expect(screen.queryByText("Protected shell")).toBeNull();
    expect(await screen.findByText("Protected shell")).toBeTruthy();
    expect(client.getQueryData(["private-stale"])).toBeUndefined();
    expect(replace).not.toHaveBeenCalled();
  });

  it("clears cache and denies failed verification", async () => {
    verify.mockRejectedValue(new Error("denied"));
    const client = mount("/catalog-workspace");
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=%2Fcatalog-workspace&forbidden=1"));
    expect(screen.queryByText("Protected shell")).toBeNull();
    expect(client.getQueryData(["private-stale"])).toBeUndefined();
    expect(logout).toHaveBeenCalled();
  });
});
