"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { useHeroBuilderStore } from "@/entities/hero";
import type { PublishedHeroPack } from "@/entities/hero";
import { ApiError } from "@/lib/api-client";
import { env } from "@/config/env";

import { loadHeroDraft, saveHeroDraft } from "./hero-draft-api";
import {
  beginDraftLoadSession,
  consumeInitialLoadSlot,
  nextLoadEpoch,
  resolveSaveCompletion,
  shouldApplyServerDraftLoad,
} from "./draft-lifecycle";
import type {
  DraftPublicationSyncResult,
  DraftSaveBlockReason,
} from "./draft-post-publication-safety";
import {
  acquireHeroDraftMutation,
  heroDraftMutationActive,
  heroDraftMutationBusy,
  releaseHeroDraftMutation,
  waitForHeroDraftMutationIdle,
} from "./hero-draft-mutation-lock";
import {
  hydrateProjectFromServerPack,
  serializeServerDraftPack,
  stablePackJson,
} from "./pack-serialization";

export type DraftLoadState = "loading" | "ready" | "error";
export type DraftSaveState = "idle" | "saving" | "saved" | "conflict" | "invalid" | "error";

export function useServerHeroDraft() {
  const [draftLoad, setDraftLoad] = useState<DraftLoadState>(env.USE_MOCK ? "ready" : "loading");
  const [draftSave, setDraftSave] = useState<DraftSaveState>("idle");
  const [draftEtag, setDraftEtag] = useState<string | null>(null);
  const [loadErrorFa, setLoadErrorFa] = useState<string | null>(null);
  const [serverBaselineReady, setServerBaselineReady] = useState(env.USE_MOCK);

  const loadEpochRef = useRef(0);
  const baselinePackRef = useRef<PublishedHeroPack | null>(null);
  const skipCategoryDockSyncRef = useRef(!env.USE_MOCK);
  const reloadAfterConflictRef = useRef(false);
  const initialLoadStartedRef = useRef(false);

  const [loadBlockedByLocalEdits, setLoadBlockedByLocalEdits] = useState(false);
  const [discardReloadConfirmPending, setDiscardReloadConfirmPending] = useState(false);
  const [packBaselineTick, setPackBaselineTick] = useState(0);
  const [saveBlockedReason, setSaveBlockedReason] =
    useState<DraftSaveBlockReason | null>(null);
  const [publicationSyncBusy, setPublicationSyncBusy] = useState(false);

  const bumpPackBaseline = useCallback(() => {
    setPackBaselineTick((n) => n + 1);
  }, []);

  const applyLoadedDraft = useCallback(
    (
      pack: PublishedHeroPack,
      etag: string,
      session: ReturnType<typeof beginDraftLoadSession>,
      options?: { forceApply?: boolean },
    ) => {
      const state = useHeroBuilderStore.getState();
      const decision = shouldApplyServerDraftLoad({
        responseEpoch: session.epoch,
        activeEpoch: loadEpochRef.current,
        localEditGeneration: state.getEditGeneration(),
        editGenerationAtLoadStart: session.editGenerationAtStart,
      });
      if (decision !== "apply") {
        const allowForced =
          options?.forceApply &&
          (decision === "ignore_local_edits" || decision === "ignore_stale_epoch");
        if (!allowForced) {
          return false;
        }
      }
      baselinePackRef.current = structuredClone(pack);
      state.importServerDraft(hydrateProjectFromServerPack(pack));
      setDraftEtag(etag);
      setDraftLoad("ready");
      setDraftSave("idle");
      setServerBaselineReady(true);
      setLoadBlockedByLocalEdits(false);
      setDiscardReloadConfirmPending(false);
      setSaveBlockedReason(null);
      skipCategoryDockSyncRef.current = true;
      bumpPackBaseline();
      return true;
    },
    [bumpPackBaseline],
  );

  const fetchAndApplyDraft = useCallback(
    async (epoch: number, options?: { forceApply?: boolean }) => {
      const session = beginDraftLoadSession(
        epoch,
        useHeroBuilderStore.getState().getEditGeneration(),
      );
      setDraftLoad("loading");
      if (!options?.forceApply) {
        setLoadErrorFa(null);
      }
      try {
        const { draft, etag } = await loadHeroDraft();
        if (epoch !== loadEpochRef.current) return;
        const decision = shouldApplyServerDraftLoad({
          responseEpoch: session.epoch,
          activeEpoch: loadEpochRef.current,
          localEditGeneration: useHeroBuilderStore.getState().getEditGeneration(),
          editGenerationAtLoadStart: session.editGenerationAtStart,
        });
        if (decision !== "apply") {
          if (decision === "ignore_local_edits") {
            if (!baselinePackRef.current) {
              setServerBaselineReady(false);
            }
            setLoadBlockedByLocalEdits(true);
            setDraftLoad("error");
            setLoadErrorFa(
              options?.forceApply
                ? "پس از تأیید بارگذاری مجدد دوباره ویرایش کردید. تغییرات ذخیره‌نشده دارید — برای جایگزینی با پیش‌نویس سرور دوباره تأیید کنید."
                : "هنگام بارگذاری پیش‌نویس سرور تغییر محلی دادید. تغییرات ذخیره‌نشده دارید — برای ادامه باید تأیید کنید که بارگذاری مجدد آن‌ها را حذف می‌کند.",
            );
          }
          return;
        }
        const applied = applyLoadedDraft(draft.draft_json, etag, session, options);
        if (!applied) {
          if (!baselinePackRef.current) {
            setServerBaselineReady(false);
          }
          setDraftLoad("error");
        }
      } catch (err) {
        if (epoch !== loadEpochRef.current) return;
        setServerBaselineReady(false);
        setDraftLoad("error");
        setLoadErrorFa(
          err instanceof Error ? err.message : "بارگذاری پیش‌نویس از سرور ناموفق بود",
        );
      }
    },
    [applyLoadedDraft],
  );

  useEffect(() => {
    if (env.USE_MOCK) return;
    if (!consumeInitialLoadSlot(initialLoadStartedRef.current)) return;
    initialLoadStartedRef.current = true;
    const epoch = nextLoadEpoch(loadEpochRef.current);
    loadEpochRef.current = epoch;
    void fetchAndApplyDraft(epoch);
  }, [fetchAndApplyDraft]);

  const reloadServerDraft = useCallback(async (options?: { force?: boolean }) => {
    if (env.USE_MOCK) return false;
    const state = useHeroBuilderStore.getState();
    if (!options?.force && state.dirty) {
      toast.message("تغییرات ذخیره‌نشده دارید — برای بارگذاری مجدد دوباره تأیید کنید");
      return false;
    }
    const epoch = nextLoadEpoch(loadEpochRef.current);
    loadEpochRef.current = epoch;
    await fetchAndApplyDraft(epoch, options?.force ? { forceApply: true } : undefined);
    return true;
  }, [fetchAndApplyDraft]);

  const requestDiscardReloadConfirmation = useCallback(() => {
    setDiscardReloadConfirmPending(true);
  }, []);

  const cancelDiscardReloadConfirmation = useCallback(() => {
    setDiscardReloadConfirmPending(false);
  }, []);

  const confirmDiscardAndReloadServerDraft = useCallback(async () => {
    if (env.USE_MOCK) return false;
    setDiscardReloadConfirmPending(false);
    if (heroDraftMutationBusy()) {
      const idle = await waitForHeroDraftMutationIdle(15_000);
      if (!idle) {
        toast.error("بارگذاری مجدد تا پایان عملیات جاری ممکن نیست — دوباره تلاش کنید.");
        return false;
      }
    }
    if (!acquireHeroDraftMutation("draft_reload")) {
      toast.error("بارگذاری مجدد تا پایان عملیات جاری ممکن نیست — دوباره تلاش کنید.");
      return false;
    }
    const epoch = nextLoadEpoch(loadEpochRef.current);
    loadEpochRef.current = epoch;
    try {
      await fetchAndApplyDraft(epoch, { forceApply: true });
      return useHeroBuilderStore.getState().getEditGeneration() >= 0;
    } finally {
      releaseHeroDraftMutation("draft_reload");
    }
  }, [fetchAndApplyDraft]);

  const saveDraft = useCallback(async () => {
    if (env.USE_MOCK) {
      toast.error("ذخیرهٔ پیش‌نویس سرور در حالت mock فعال نیست");
      return;
    }
    if (publicationSyncBusy) {
      return;
    }
    if (saveBlockedReason) {
      toast.error("ذخیره موقتاً غیرفعال است — ابتدا وضعیت پیش‌نویس را با سرور هماهنگ کنید.");
      return;
    }
    if (!draftEtag) {
      toast.error("نسخهٔ پیش‌نویس مشخص نیست — صفحه را دوباره بارگذاری کنید");
      return;
    }
    const baseline = baselinePackRef.current;
    if (!baseline) {
      toast.error("پایهٔ پیش‌نویس بارگذاری نشده است");
      return;
    }

    const state = useHeroBuilderStore.getState();
    const blockers = state.validationIssues();
    if (blockers.length) {
      setDraftSave("invalid");
      toast.error(blockers[0]!.message);
      return;
    }

    if (!acquireHeroDraftMutation("save")) {
      return;
    }

    const editAtSaveStart = state.getEditGeneration();
    const pack = serializeServerDraftPack(state.project, baseline);
    const submittedJson = stablePackJson(pack);

    setDraftSave("saving");
    try {
      const { etag } = await saveHeroDraft(pack, draftEtag);
      const after = useHeroBuilderStore.getState();
      const currentPack = serializeServerDraftPack(after.project, baseline);
      const completion = resolveSaveCompletion({
        editGenerationAtSaveStart: editAtSaveStart,
        currentEditGeneration: after.getEditGeneration(),
        submittedPackJson: submittedJson,
        currentPackJson: stablePackJson(currentPack),
      });
      setDraftEtag(etag);
      baselinePackRef.current = structuredClone(pack);
      bumpPackBaseline();
      if (completion.markClean) {
        after.markClean(editAtSaveStart);
        setDraftSave("saved");
        toast.success("پیش‌نویس ذخیره شد");
      } else if (completion.notifyPartial) {
        setDraftSave("idle");
        toast.message("ذخیره انجام شد؛ تغییرات جدید هنوز ذخیره‌نشده است");
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 412) {
        setDraftSave("conflict");
        toast.error("نسخهٔ پیش‌نویس روی سرور عوض شده — بدون بازنویسی، دوباره بارگذاری کنید");
        return;
      }
      if (err instanceof ApiError && err.status === 422) {
        setDraftSave("invalid");
        const first = Object.values(err.fieldErrors)[0];
        toast.error(first ?? err.message);
        return;
      }
      setDraftSave("error");
      toast.error(err instanceof Error ? err.message : "ذخیرهٔ پیش‌نویس ناموفق بود");
    } finally {
      releaseHeroDraftMutation("save");
    }
  }, [draftEtag, bumpPackBaseline, publicationSyncBusy, saveBlockedReason]);

  const getPublishablePack = useCallback((): PublishedHeroPack | null => {
    const baseline = baselinePackRef.current;
    if (!baseline || draftLoad !== "ready") {
      return null;
    }
    return serializeServerDraftPack(useHeroBuilderStore.getState().project, baseline);
  }, [draftLoad, packBaselineTick]);

  const syncDraftAfterPublication = useCallback(async (): Promise<DraftPublicationSyncResult> => {
    if (env.USE_MOCK) {
      return { kind: "reloaded" };
    }

    const failBlocked = (message: string): DraftPublicationSyncResult => {
      setSaveBlockedReason("post_publication_sync_failed");
      return { kind: "failed", message };
    };

    if (heroDraftMutationBusy()) {
      const active = heroDraftMutationActive();
      if (active === "publication") {
        // Nest under the in-flight publish/rollback transaction — never wait for parent idle (deadlock).
      } else if (active === "save" || active === "publication_sync") {
        if (!(await waitForHeroDraftMutationIdle())) {
          return failBlocked(
            "همگام‌سازی پیش‌نویس پس از انتشار متوقف شد — عملیات دیگر در حال انجام بود",
          );
        }
      } else {
        return failBlocked("همگام‌سازی پیش‌نویس هم‌زمان با عملیات دیگر ممکن نیست");
      }
    }

    if (!acquireHeroDraftMutation("publication_sync")) {
      return failBlocked("همگام‌سازی پیش‌نویس هم‌زمان با عملیات دیگر ممکن نیست");
    }

    setPublicationSyncBusy(true);
    const editAtSyncStart = useHeroBuilderStore.getState().getEditGeneration();
    try {
      const { draft, etag } = await loadHeroDraft();
      const dirty = useHeroBuilderStore.getState().dirty;
      if (dirty) {
        setDraftEtag(etag);
        setSaveBlockedReason("server_revision_advanced");
        bumpPackBaseline();
        toast.message(
          "ETag پیش‌نویس سرور به‌روز شد. تغییرات محلی حفظ شده‌اند؛ برای ذخیره، ابتدا بارگذاری مجدد یا حذف تغییرات محلی را تأیید کنید.",
        );
        return { kind: "etag_blocked", saveBlocked: true };
      }
      const epoch = nextLoadEpoch(loadEpochRef.current);
      loadEpochRef.current = epoch;
      const session = beginDraftLoadSession(epoch, editAtSyncStart);
      const applied = applyLoadedDraft(draft.draft_json, etag, session, { forceApply: true });
      if (!applied) {
        return failBlocked("همگام‌سازی پیش‌نویس پس از انتشار ناموفق بود");
      }
      return { kind: "reloaded" };
    } catch (err) {
      return failBlocked(
        err instanceof Error ? err.message : "بارگذاری پیش‌نویس پس از انتشار ناموفق بود",
      );
    } finally {
      setPublicationSyncBusy(false);
      releaseHeroDraftMutation("publication_sync");
    }
  }, [applyLoadedDraft, bumpPackBaseline]);

  const canSaveDraft =
    !env.USE_MOCK &&
    serverBaselineReady &&
    draftLoad === "ready" &&
    !saveBlockedReason &&
    !publicationSyncBusy;

  return {
    draftLoad,
    draftSave,
    canSaveDraft,
    loadErrorFa,
    reloadAfterConflictRef,
    reloadServerDraft,
    saveDraft,
    skipCategoryDockSyncRef,
    loadBlockedByLocalEdits,
    discardReloadConfirmPending,
    requestDiscardReloadConfirmation,
    cancelDiscardReloadConfirmation,
    confirmDiscardAndReloadServerDraft,
    getPublishablePack,
    syncDraftAfterPublication,
    packBaselineTick,
    saveBlockedReason,
    publicationSyncBusy,
    heroDraftMutationBusy: publicationSyncBusy || draftSave === "saving",
  };
}

export type { DraftPublicationSyncResult } from "./draft-post-publication-safety";
