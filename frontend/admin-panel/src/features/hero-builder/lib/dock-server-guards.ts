import { toast } from "sonner";

import {
  isCanonicalRebornDockKey,
  isServerRebornFiveDraftMode,
  REBORN_FIVE_CONTRACT_HINT_FA,
} from "./reborn-five-contract";

export function isServerDraftContractLocked(): boolean {
  return isServerRebornFiveDraftMode();
}

export function shouldSyncDockCategoriesOnMount(contractLocked: boolean): boolean {
  return !contractLocked;
}

export function canRunLegacyDockPublish(contractLocked: boolean): boolean {
  return !contractLocked;
}

export function canSyncSlidesFromDock(contractLocked: boolean): boolean {
  return !contractLocked;
}

/** Block structural dock mutations for canonical reborn-5 keys in server-draft mode. */
export function guardCanonicalDockMutation(orbKey?: string): boolean {
  if (!isServerDraftContractLocked()) {
    return true;
  }
  if (orbKey && isCanonicalRebornDockKey(orbKey)) {
    toast.message(REBORN_FIVE_CONTRACT_HINT_FA);
    return false;
  }
  if (!orbKey) {
    toast.message(REBORN_FIVE_CONTRACT_HINT_FA);
    return false;
  }
  return true;
}

export function guardAnyDockStructuralAction(): boolean {
  if (!isServerDraftContractLocked()) {
    return true;
  }
  toast.message(REBORN_FIVE_CONTRACT_HINT_FA);
  return false;
}
