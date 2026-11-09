export type HeroDraftMutationPhase = "save" | "publication" | "publication_sync" | "draft_reload";

let active: HeroDraftMutationPhase | null = null;
let nestedUnderPublication = false;

export function heroDraftMutationActive(): HeroDraftMutationPhase | null {
  return active;
}

export function heroDraftMutationBusy(): boolean {
  return active !== null;
}

/**
 * Synchronous exclusive lock for save / publish / rollback / post-publish sync / authorized reload.
 * `publication_sync` may nest under an active `publication` transaction.
 */
export function acquireHeroDraftMutation(phase: HeroDraftMutationPhase): boolean {
  if (active === null) {
    active = phase;
    nestedUnderPublication = false;
    return true;
  }
  if (phase === "publication_sync" && active === "publication") {
    nestedUnderPublication = true;
    active = "publication_sync";
    return true;
  }
  return false;
}

export function releaseHeroDraftMutation(phase: HeroDraftMutationPhase): void {
  if (active !== phase) return;
  if (phase === "publication_sync" && nestedUnderPublication) {
    active = "publication";
    nestedUnderPublication = false;
    return;
  }
  active = null;
  nestedUnderPublication = false;
}

export async function waitForHeroDraftMutationIdle(
  timeoutMs = 120_000,
  pollMs = 10,
): Promise<boolean> {
  const start = Date.now();
  while (heroDraftMutationBusy()) {
    if (Date.now() - start >= timeoutMs) {
      return false;
    }
    await new Promise((resolve) => setTimeout(resolve, pollMs));
  }
  return true;
}

/** Test-only */
export function resetHeroDraftMutationLockForTests(): void {
  active = null;
  nestedUnderPublication = false;
}
