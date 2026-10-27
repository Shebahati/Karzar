import type { PublishedHeroPack } from "@/entities/hero";

export type LoadApplyDecision = "apply" | "ignore_stale_epoch" | "ignore_local_edits";

export function shouldApplyServerDraftLoad(params: {
  responseEpoch: number;
  activeEpoch: number;
  localEditGeneration: number;
  editGenerationAtLoadStart: number;
}): LoadApplyDecision {
  if (params.responseEpoch !== params.activeEpoch) {
    return "ignore_stale_epoch";
  }
  if (params.localEditGeneration > params.editGenerationAtLoadStart) {
    return "ignore_local_edits";
  }
  return "apply";
}

export type SaveCompletionDecision = {
  markClean: boolean;
  notifySaved: boolean;
  notifyPartial: boolean;
};

export function resolveSaveCompletion(params: {
  editGenerationAtSaveStart: number;
  currentEditGeneration: number;
  submittedPackJson: string;
  currentPackJson: string;
}): SaveCompletionDecision {
  const generationUnchanged = params.currentEditGeneration === params.editGenerationAtSaveStart;
  const payloadUnchanged = params.submittedPackJson === params.currentPackJson;
  if (generationUnchanged && payloadUnchanged) {
    return { markClean: true, notifySaved: true, notifyPartial: false };
  }
  return { markClean: false, notifySaved: false, notifyPartial: generationUnchanged === false };
}

export function nextLoadEpoch(current: number): number {
  return current + 1;
}

export type DraftLoadSession = {
  epoch: number;
  editGenerationAtStart: number;
};

export function beginDraftLoadSession(activeEpoch: number, localEditGeneration: number): DraftLoadSession {
  return { epoch: activeEpoch, editGenerationAtStart: localEditGeneration };
}


export function consumeInitialLoadSlot(alreadyStarted: boolean): boolean {
  return !alreadyStarted;
}
