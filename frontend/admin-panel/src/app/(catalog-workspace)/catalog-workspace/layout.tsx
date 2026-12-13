import type { ReactNode } from "react";

import { AuthGate } from "@/components/auth-gate";
import { CatalogWorkspaceShell } from "@/components/catalog-workspace/workspace-shell";
import { SessionExpiryWatcher } from "@/hooks/use-session-expiry";

export default function CatalogWorkspaceLayout({ children }: { children: ReactNode }) {
  // Preview only: AuthGate still admits super_admin exclusively.
  return (
    <AuthGate>
      <SessionExpiryWatcher />
      <CatalogWorkspaceShell>{children}</CatalogWorkspaceShell>
    </AuthGate>
  );
}
