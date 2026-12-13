import type { NextRequest } from "next/server";
import { readStaffSession } from "./admin-session-token";
import { ADMIN_SESSION_COOKIE } from "./session-cookie";
import { staffIdentity } from "./staff-access";

/**
 * The edge cookie is only a navigation hint. Internal file operations require
 * current backend authorization and the same identity as the signed cookie.
 */
export async function hasLiveSuperAdmin(
  request: NextRequest,
  allowLocalMockRead = false,
): Promise<boolean> {
  try {
    const signed = await readStaffSession(request.cookies.get(ADMIN_SESSION_COOKIE)?.value);
    if (signed?.role !== "super_admin") return false;

    // Local mock preview is read-only. Never authorize publication via mock mode.
    if (allowLocalMockRead && process.env.NODE_ENV !== "production" &&
        (process.env.NEXT_PUBLIC_USE_MOCK ?? "false").toLowerCase() === "true") {
      return true;
    }

    const authorization = request.headers.get("authorization");
    if (!authorization || !/^Bearer\s+\S+$/i.test(authorization)) return false;

    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1").replace(/\/+$/, "");
    const response = await fetch(`${base}/auth/me`, {
      headers: { Authorization: authorization, Accept: "application/json" },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5_000),
    });
    if (!response.ok) return false;
    const live = staffIdentity(await response.json());
    return live?.role === "super_admin" && live.id === signed.id;
  } catch {
    // Network, configuration, signature and malformed response errors all deny.
    return false;
  }
}
