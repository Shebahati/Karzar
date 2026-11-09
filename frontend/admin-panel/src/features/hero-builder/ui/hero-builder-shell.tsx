"use client";

import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  featuredIndexForSlide,
  MOBILE_COMPOSE_PRESETS,
  useHeroBuilderStore,
} from "@/entities/hero";
import type { MobileComposePreset } from "@/entities/hero";
import { useCategories } from "@/features/catalog/queries";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { env } from "@/config/env";
import { useServerHeroDraft } from "../lib/use-server-hero-draft";
import { useHeroPublishedSummary } from "../lib/use-hero-published-summary";
import { useHeroRevisions } from "../lib/use-hero-revisions";
import { useHeroServerValidation } from "../lib/use-hero-server-validation";
import { isHeroPublicationUiEnabled } from "../lib/hero-publication-config";
import { HeroPublishDialog } from "./hero-publish-dialog";
import { HeroRollbackDialog } from "./hero-rollback-dialog";
import { HeroRevisionHistoryPanel } from "./hero-revision-history-panel";
import type { HeroRevisionSummaryDto } from "../lib/hero-publication-types";
import { isServerRebornFiveDraftMode } from "../lib/reborn-five-contract";
import { stablePackJson } from "../lib/pack-serialization";
import {
  HERO_PUBLICATION_SUCCESS_DB_ONLY_FA,
  HERO_STOREFRONT_UNCHANGED_FA,
} from "../lib/hero-publication-config";
import { releaseHeroDraftMutation } from "../lib/hero-draft-mutation-lock";
import { runPostPublicationWorkspaceRefresh } from "../lib/post-publication-workspace-refresh";
import { HeroDockManager } from "./hero-dock-manager";
import { HeroPreview } from "./hero-preview";
import { HeroSettingsSidebar } from "./hero-settings-sidebar";
import { HeroSlideRail } from "./hero-slide-rail";
import { HeroStudioStatusPanel } from "./hero-studio-status-panel";
import {
  HeroStudioContractNote,
  HeroStudioDraftConflictBanner,
  HeroStudioPostPublicationBanner,
  HeroStudioToolbar,
} from "./hero-studio-chrome";

function resolveSlidePreset(
  slide: { mobilePreset?: MobileComposePreset } | undefined,
  projectPreset: MobileComposePreset | undefined,
): MobileComposePreset {
  return slide?.mobilePreset ?? projectPreset ?? "balanced";
}

type WorkspaceMode = "edit" | "dock";

export function HeroBuilderShell() {
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceMode>("edit");
  const draft = useServerHeroDraft();
  const {
    draftLoad,
    draftSave,
    loadErrorFa,
    reloadAfterConflictRef,
    reloadServerDraft,
    saveDraft,
    canSaveDraft,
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
  } = draft;

  const { state: publishedState, reload: reloadPublished } = useHeroPublishedSummary();
  const { state: revisionsState, reload: reloadRevisions } = useHeroRevisions(true);
  const [publishOpen, setPublishOpen] = useState(false);
  const [rollbackTarget, setRollbackTarget] = useState<HeroRevisionSummaryDto | null>(null);
  const publicationUi = isHeroPublicationUiEnabled();
  const store = useHeroBuilderStore();
  const { data: tree = [] } = useCategories();
  const { project, dirty } = store;
  const config = store.activeConfig();
  const activeSlide = store.activeSlide();
  const activeMobilePreset = resolveSlidePreset(activeSlide, project.mobilePreset);
  const issues = store.validationIssues();
  const contractLocked = isServerRebornFiveDraftMode();
  const publishablePackJson = useMemo(() => {
    void packBaselineTick;
    const pack = getPublishablePack();
    return pack ? stablePackJson(pack) : null;
  }, [getPublishablePack, packBaselineTick, project]);

  const validationEnabled =
    publicationUi &&
    draftLoad === "ready" &&
    !dirty &&
    !saveBlockedReason &&
    !publicationSyncBusy &&
    draftSave !== "saving" &&
    draftSave !== "conflict" &&
    publishablePackJson !== null;

  const serverValidation = useHeroServerValidation(publishablePackJson, validationEnabled);

  const publishedRevisionId =
    publishedState.status === "ready" ? publishedState.summary.revisionId : null;

  const serverValidationReady = serverValidation.state.status === "valid";

  const canPublish =
    publicationUi &&
    draftLoad === "ready" &&
    !dirty &&
    !saveBlockedReason &&
    !publicationSyncBusy &&
    draftSave !== "saving" &&
    draftSave !== "conflict" &&
    issues.length === 0 &&
    serverValidationReady;

  const refreshAfterPublication = async () => {
    try {
      const sync = await runPostPublicationWorkspaceRefresh({
        reloadPublished,
        reloadRevisions,
        syncDraftAfterPublication,
      });
      if (sync.kind === "failed") {
        toast.error(sync.message);
        return;
      }
      toast.success(HERO_PUBLICATION_SUCCESS_DB_ONLY_FA);
      toast.message(HERO_STOREFRONT_UNCHANGED_FA);
      await serverValidation.runValidate();
    } finally {
      releaseHeroDraftMutation("publication");
    }
  };

  const requestRollback = (revision: HeroRevisionSummaryDto) => {
    if (dirty) {
      toast.error("قبل از بازگشت نسخه، پیش‌نویس را ذخیره کنید یا تغییرات ذخیره‌نشده را مدیریت کنید.");
      return;
    }
    if (draftLoad !== "ready" || draftSave === "saving" || publicationSyncBusy) {
      toast.error("تا پایان بارگذاری یا ذخیرهٔ پیش‌نویس، بازگشت نسخه ممکن نیست.");
      return;
    }
    if (saveBlockedReason) {
      toast.error("ابتدا تعارض پیش‌نویس پس از انتشار را با بارگذاری مجدد حل کنید.");
      return;
    }
    if (!publishedRevisionId) {
      toast.error("نسخهٔ منتشرشدهٔ فعلی مشخص نیست — تاریخچه را به‌روز کنید.");
      return;
    }
    setRollbackTarget(revision);
  };

  useEffect(() => {
    if (!dirty || env.USE_MOCK) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  useEffect(() => {
    if (skipCategoryDockSyncRef.current) return;
    const l1 = tree.filter((r) => r.parent_id == null);
    if (!l1.length) return;
    store.syncCategoryDockFromRoots(l1, { appendNew: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tree]);

  const frameWidth =
    project.previewDevice === "desktop"
      ? "100%"
      : project.previewDevice === "tablet"
        ? "min(820px, 100%)"
        : "min(390px, 100%)";

  const frameAspect =
    project.previewDevice === "mobile"
      ? "9 / 16"
      : project.previewDevice === "tablet"
        ? "3 / 4"
        : "16 / 10";

  const useMobileHeroArt = project.previewDevice === "mobile";
  const previewLockDrag =
    project.previewDevice === "mobile" || contractLocked || project.previewDevice === "tablet";

  const draftSaveLabel =
    draftLoad === "loading"
      ? "پیش‌نویس: بارگذاری"
      : dirty
        ? "پیش‌نویس: ذخیره‌نشده"
        : draftSave === "saved"
          ? "پیش‌نویس: همگام با سرور"
          : draftSave === "conflict"
            ? "پیش‌نویس: تعارض ETag"
            : "پیش‌نویس: سرور";

  const handleConflictReload = () => {
    if (dirty && !reloadAfterConflictRef.current) {
      reloadAfterConflictRef.current = true;
      toast.message("برای بارگذاری مجدد دوباره کلیک کنید — تغییرات محلی پاک می‌شود");
      return;
    }
    reloadAfterConflictRef.current = false;
    void reloadServerDraft({ force: true });
  };

  const recoveryAlerts = (
    <>
      <HeroStudioContractNote />
      {draftLoad === "error" && loadErrorFa ? (
        <DraftLoadErrorAlert
          loadErrorFa={loadErrorFa}
          loadBlockedByLocalEdits={loadBlockedByLocalEdits}
          discardReloadConfirmPending={discardReloadConfirmPending}
          onRequestDiscard={() => requestDiscardReloadConfirmation()}
          onConfirmDiscard={() => void confirmDiscardAndReloadServerDraft()}
          onCancelDiscard={() => cancelDiscardReloadConfirmation()}
          onRetry={() => void reloadServerDraft()}
        />
      ) : null}
      {saveBlockedReason ? (
        <HeroStudioPostPublicationBanner
          reason={saveBlockedReason}
          confirmPending={discardReloadConfirmPending}
          onRequestDiscard={() => requestDiscardReloadConfirmation()}
          onConfirmDiscard={() => void confirmDiscardAndReloadServerDraft()}
          onCancelDiscard={() => cancelDiscardReloadConfirmation()}
        />
      ) : null}
      {draftSave === "conflict" ? (
        <HeroStudioDraftConflictBanner onReloadClick={handleConflictReload} />
      ) : null}
    </>
  );

  const chrome = (
    <>
      <HeroStudioToolbar
        mode={workspaceMode}
        draftSave={draftSave}
        canSaveDraft={canSaveDraft}
        onSaveDraft={() => void saveDraft()}
        canPublish={canPublish}
        onPublishClick={() => setPublishOpen(true)}
      />
      <HeroStudioStatusPanel
        draftLoad={draftLoad}
        draftSave={draftSave}
        dirty={dirty}
        issues={issues}
        publishedState={publishedState}
        serverValidation={serverValidation.state}
      />
      <HeroRevisionHistoryPanel
        state={revisionsState}
        publishedRevisionId={publishedRevisionId}
        onReload={() => void reloadRevisions()}
        onRequestRollback={requestRollback}
        rollbackBlocked={
          dirty ||
          draftLoad !== "ready" ||
          draftSave === "saving" ||
          publicationSyncBusy ||
          !!saveBlockedReason
        }
      />
      <HeroPublishDialog
        open={publishOpen}
        onOpenChange={setPublishOpen}
        publishedRevisionId={publishedRevisionId}
        draftSummary={`${project.slides.filter((s) => !s.isPlaceholder).length} اسلاید فعال · کمپین reborn-5`}
        onPublished={() => void refreshAfterPublication()}
      />
      <HeroRollbackDialog
        open={rollbackTarget != null}
        onOpenChange={(open) => {
          if (!open) setRollbackTarget(null);
        }}
        target={rollbackTarget}
        currentPublishedRevisionId={publishedRevisionId}
        onRolledBack={() => void refreshAfterPublication()}
      />
      {recoveryAlerts}
    </>
  );

  if (workspaceMode === "dock") {
    return (
      <div
        className="flex min-h-[calc(100vh-7.5rem)] flex-col gap-3"
        data-testid="hero-studio-dock-workspace"
      >
        {chrome}
        <HeroDockManager onBack={() => setWorkspaceMode("edit")} />
      </div>
    );
  }

  return (
    <div
      dir="rtl"
      className="flex min-h-[calc(100vh-7.5rem)] flex-col gap-3"
      data-testid="hero-studio-v2-workspace"
    >
      {chrome}

      <div
        className="flex min-h-0 flex-1 flex-col gap-3 min-[1680px]:flex-row min-[1680px]:items-stretch"
        data-testid="hero-studio-workspace-grid"
      >
        <HeroSlideRail
          draftSaveLabel={draftSaveLabel}
          onOpenDock={() => setWorkspaceMode("dock")}
        />

        <section
          className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 min-[1680px]:min-w-[min(100%,42rem)]"
          data-testid="hero-studio-preview-column"
        >
          {project.previewDevice === "mobile" && activeSlide && !activeSlide.isPlaceholder ? (
            <div className="rounded-2xl border border-[#E8E8E8] bg-card p-3 shadow-sm">
              <MobilePresetPicker
                activeMobilePreset={activeMobilePreset}
                slideId={activeSlide.id}
              />
            </div>
          ) : null}

          <div className="flex min-h-[28rem] flex-1 flex-col overflow-x-hidden overflow-y-auto rounded-[1.5rem] bg-[linear-gradient(165deg,#ececec,#f7f7f7)] p-3 shadow-sm ring-1 ring-inset ring-[#E0E0E0] sm:p-4">
            <div
              className="mx-auto w-full max-w-full transition-all duration-300"
              style={{ width: frameWidth, maxWidth: "100%" }}
            >
              <div
                style={{ aspectRatio: frameAspect }}
                className="w-full min-h-[12rem] overflow-hidden rounded-2xl"
                data-testid="hero-studio-preview-frame"
              >
                <HeroPreview
                  className="!h-full !min-h-0 rounded-2xl"
                  config={config}
                  selectedLayerId={store.selectedLayerId}
                  showGrid={project.showGrid && project.previewDevice === "desktop" && !contractLocked}
                  gridSize={project.gridSize}
                  lockDrag={previewLockDrag}
                  useMobileBackground={useMobileHeroArt}
                  mobilePreset={
                    project.previewDevice === "mobile" ? activeMobilePreset : null
                  }
                  featuredOrbs={project.categoryDock?.categories
                    ?.filter((c) => c.featuredOrder != null)
                    .sort((a, b) => (a.featuredOrder ?? 0) - (b.featuredOrder ?? 0))
                    .map((c) => ({ key: c.key, name: c.name, icon: c.icon }))}
                  activeOrbIndex={featuredIndexForSlide(activeSlide, project.categoryDock)}
                  onSelectOrb={(orbKey) => {
                    const linked = project.slides.find(
                      (s) => s.config.linkedOrbKey === orbKey && !s.isPlaceholder,
                    );
                    if (linked) {
                      store.selectSlide(linked.id);
                      return;
                    }
                    toast.message("این پاور به اسلایدی وصل نیست — از داک وصل کنید");
                  }}
                  onSelectLayer={store.selectLayer}
                  onMoveLayer={store.moveLayer}
                />
              </div>
            </div>
            <p className="mt-3 text-center text-[11px] font-bold text-[#5E5F5E]">
              پیش‌نمایش سازنده — نه رندر نهایی فروشگاه
            </p>
          </div>
        </section>

        <HeroStudioSettingsColumn previewDevice={project.previewDevice} />
      </div>
    </div>
  );
}

function HeroStudioSettingsColumn({ previewDevice }: { previewDevice: "desktop" | "tablet" | "mobile" }) {
  return (
    <aside
      className={cn(
        "flex min-h-0 w-full shrink-0 flex-col overflow-hidden rounded-[1.5rem] border border-[#E8E8E8] bg-card shadow-sm",
        "max-[1679px]:max-h-[min(42vh,28rem)]",
        "min-[1680px]:w-[min(22rem,24vw)]",
      )}
      data-testid="hero-studio-settings-column"
    >
      <div className="shrink-0 border-b border-[#E8E8E8] px-3 py-2">
        <p className="text-xs font-bold text-[#5E5F5E]">
          {previewDevice === "mobile" ? "ویرایش · موبایل (متن و CTA)" : "ویرایش اسلاید"}
        </p>
      </div>
      <div className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto p-3">
        <HeroSettingsSidebar />
      </div>
    </aside>
  );
}

function MobilePresetPicker({
  activeMobilePreset,
  slideId,
}: {
  activeMobilePreset: MobileComposePreset;
  slideId: string;
}) {
  const store = useHeroBuilderStore();
  return (
    <>
      <MobilePresetHeader />
      <MobilePresetGrid
        activeMobilePreset={activeMobilePreset}
        onSelect={(id: MobileComposePreset) => store.setSlideMobilePreset(slideId, id)}
      />
    </>
  );
}

function MobilePresetHeader() {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-2 px-1">
      <h2 className="text-xs font-black text-[#1A1A1A]">قالب موبایل این اسلاید</h2>
      <span className="text-[10px] text-[#5E5F5E]">متن/CTA — چیدمان کمپین ثابت</span>
    </div>
  );
}

function MobilePresetGrid({
  activeMobilePreset,
  onSelect,
}: {
  activeMobilePreset: MobileComposePreset;
  onSelect: (id: MobileComposePreset) => void;
}) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {MOBILE_COMPOSE_PRESETS.map((p) => {
        const selected = activeMobilePreset === p.id;
        return (
          <button
            key={p.id}
            type="button"
            onClick={() => onSelect(p.id)}
            className={cn(
              "rounded-xl px-3 py-2.5 text-start transition ring-1 ring-inset",
              selected
                ? "bg-[#D02327] text-white ring-[#D02327]"
                : "bg-[#F5F5F5] text-[#1A1A1A] ring-[#E8E8E8] hover:bg-[#EFEFEF]",
            )}
          >
            <div className="text-[11px] font-black">{p.label}</div>
            <div
              className={cn(
                "mt-0.5 text-[9px] leading-snug",
                selected ? "text-white/80" : "text-[#5E5F5E]",
              )}
            >
              {p.hint}
            </div>
          </button>
        );
      })}
    </div>
  );
}

function DraftLoadErrorAlert({
  loadErrorFa,
  loadBlockedByLocalEdits,
  discardReloadConfirmPending,
  onRequestDiscard,
  onConfirmDiscard,
  onCancelDiscard,
  onRetry,
}: {
  loadErrorFa: string;
  loadBlockedByLocalEdits: boolean;
  discardReloadConfirmPending: boolean;
  onRequestDiscard: () => void;
  onConfirmDiscard: () => void;
  onCancelDiscard: () => void;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      data-testid="hero-studio-draft-load-error"
      className="rounded-2xl border border-[#D02327]/30 bg-[#FFF5F5] px-4 py-3 text-xs font-bold leading-relaxed text-[#D02327]"
    >
      <p>{loadErrorFa}</p>
      {loadBlockedByLocalEdits ? (
        <div className="mt-3 flex flex-wrap gap-2">
          {!discardReloadConfirmPending ? (
            <Button type="button" size="sm" variant="outline" onClick={onRequestDiscard}>
              بارگذاری مجدد از سرور (حذف تغییرات محلی)
            </Button>
          ) : (
            <>
              <Button type="button" size="sm" variant="outline" onClick={onConfirmDiscard}>
                بله، حذف تغییرات محلی و بارگذاری مجدد
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={onCancelDiscard}>
                انصراف
              </Button>
            </>
          )}
        </div>
      ) : (
        <Button type="button" size="sm" variant="outline" className="mt-2" onClick={onRetry}>
          تلاش دوباره
        </Button>
      )}
    </div>
  );
}
