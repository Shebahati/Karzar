"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";

import { authService } from "@/services/auth";
import { Skeleton } from "@/components/ui/skeleton";
import { canAccessStaffPath, staffDestination, staffIdentity } from "@/lib/staff-access";

const sessionKeys = new WeakMap<QueryClient, string>();

/** Backend identity is authoritative. Never mount a privileged shell on a cookie alone. */
export function AuthGate({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const client = useQueryClient();
  const [verified, setVerified] = useState<{ path: string; identity: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    let busy = false;

    async function verify() {
      if (busy) return;
      busy = true;
      try {
        const identity = staffIdentity(await authService.assertAdminSession());
        if (!identity) throw new Error("FORBIDDEN");
        if (cancelled) return;
        const key = identity.role + ":" + identity.id;
        const previous = sessionKeys.get(client);
        if (!canAccessStaffPath(identity.role, pathname)) {
          setVerified(null);
          client.clear();
          sessionKeys.delete(client);
          router.replace(staffDestination(identity.role, null));
          return;
        }
        if (previous !== key) {
          client.clear();
          sessionKeys.set(client, key);
        }
        setVerified({ path: pathname, identity: key });
      } catch {
        if (cancelled) return;
        setVerified(null);
        client.clear();
        sessionKeys.delete(client);
        void authService.logout();
        router.replace("/login?next=" + encodeURIComponent(pathname) + "&forbidden=1");
      } finally {
        busy = false;
      }
    }

    void verify();
    const interval = window.setInterval(() => { void verify(); }, 60_000);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [pathname, router, client]);

  if (verified?.path !== pathname) {
    return (
      <div className="flex min-h-screen flex-col gap-4 bg-background p-8">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full max-w-4xl" />
      </div>
    );
  }

  return <div key={verified.identity} className="contents">{children}</div>;
}
