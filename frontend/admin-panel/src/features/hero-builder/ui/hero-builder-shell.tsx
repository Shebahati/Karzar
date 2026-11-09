"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  featuredIndexForSlide,
  MOBILE_COMPOSE_PRESETS,
  useHeroBuilderStore,
} from "@/entities/hero";
import type { MobileComposePreset } from "@/entities/hero";
import { useCategories } from "@/features/catalog/queries";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { env } from "@/config/env";
import { useServerHeroDraft } from "../lib/use-server-hero-draft";
import { useHeroPublishedSummary } from "../lib/use-hero-published-summary";
import {
  isServerRebornFiveDraftMode,
  REBORN_FIVE_CONTRACT_HINT_FA,
} from "../lib/reborn-five-contract";
import { HERO_PUBLISH_DISABLED_EXPLANATION_FA } from "../lib/hero-published-api";
import { HeroDockManager } from "./hero-dock-manager";
import { HeroPreview } from "./hero-preview";
import { HeroSettingsSidebar } from "./hero-settings-sidebar";
import { HeroSlideRail } from "./hero-slide-rail";
import { HeroStudioStatusPanel } from "./hero-studio-status-panel";

function resolveSlidePreset(
  slide: { mobilePreset?: MobileComposePreset } | undefined,
  projectPreset: MobileComposePreset | undefined,
): MobileComposePreset {
  return slide?.mobilePreset ?? projectPreset ?? "balanced";
}

type WorkspaceMode = "edit" | "dock";

export function HeroBuilderShell() {
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceMode>("edit");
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
  } = useServerHeroDraft();

  const publishedState = useHeroPublishedSummary();
  const store = useHeroBuilderStore();
  const { data: tree = [] } = useCategories();
  const { project, dirty } = store;
  const config = store.activeConfig();
  const activeSlide = store.activeSlide();
  const activeMobilePreset = resolveSlidePreset(activeSlide, project.mobilePreset);
  const issues = store.validationIssues();
  const contractLocked = isServerRebornFiveDraftMode();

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

  if (workspaceMode === "dock") {
    return (
      <div className="flex min-h-[calc(100vh-7.5rem)] flex-col gap-3">
        <HeroStudioStatusPanel
          draftLoad={draftLoad}
          draftSave={draftSave}
          dirty={dirty}
          issues={issues}
          publishedState={publishedState}
        />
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
      <header className="rounded-2xl border border-[#E8E8E8] bg-card px-4 py-3 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-black text-[#1A1A1A]">استودیو هیرو</h1>
            <p className="text-[11px] font-bold text-[#5E5F5E]">ویرایش کمپین پنج‌اسلایدی (reborn-5@v1)</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-xl bg-[#F5F5F5] p-1">
              {(["desktop", "tablet", "mobile"] as const).map((device) => (
                <button
                  key={device}
                  type="button"
                  onClick={() => store.setPreviewDevice(device)}
                  className={cn(
                    "rounded-lg px-3 py-1.5 text-[11px] font-bold transition",
                    project.previewDevice === device
                      ? "bg-[#D02327] text-white shadow-sm"
                      : "text-[#5E5F5E] hover:text-[#1A1A1A]",
                  )}
                >
                  {device === "desktop" ? "دسکتاپ" : device === "tablet" ? "تبلت" : "موبایل"}
                </button>
              ))}
            </div>
            <div className="hidden items-center gap-2 rounded-xl bg-[#F5F5F5] px-2.5 py-1.5 sm:flex">
              <span className="text-[11px] font-bold text-[#5E5F5E]">گرید</span>
              <Switch
                checked={project.showGrid}
                onCheckedChange={(showGrid) => store.setGrid({ showGrid })}
                disabled={project.previewDevice === "mobile" || contractLocked}
              />
            </div>
            <Button type="button" variant="ghost" size="sm" onClick={store.undo}>
              بازگشت
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={store.redo}>
              جلو
            </Button>
            <Button
              type="button"
              size="sm"
              className="bg-[#D02327] hover:bg-[#B81E22]"
              disabled={!canSaveDraft || draftSave === "saving"}
              onClick={() => void saveDraft()}
            >
              {draftSave === "saving" ? "در حال ذخیره…" : "ذخیرهٔ پیش‌نویس"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled
              title={HERO_PUBLISH_DISABLED_EXPLANATION_FA}
            >
              انتشار (غیرفعال)
            </Button>
          </div>
        </div>
      </header>

      <HeroStudioStatusPanel
        draftLoad={draftLoad}
        draftSave={draftSave}
        dirty={dirty}
        issues={issues}
        publishedState={publishedState}
      />

      {contractLocked ? (
        <div
          role="note"
          className="rounded-2xl border border-[#E8E8E8] bg-white px-4 py-2 text-[11px] font-bold leading-relaxed text-[#5E5F5E]"
        >
          {REBORN_FIVE_CONTRACT_HINT_FA}
        </div>
      ) : null}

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

      {draftSave === "conflict" ? (
        <div className="rounded-2xl border border-amber-400/80 bg-amber-50 px-4 py-3 text-xs font-bold leading-relaxed text-amber-950">
          نسخهٔ پیش‌نویس روی سرور جدیدتر است. بارگذاری مجدد، تغییرات محلی را حذف می‌کند.
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="ms-2"
            onClick={() => {
              if (dirty && !reloadAfterConflictRef.current) {
                reloadAfterConflictRef.current = true;
                toast.message("برای بارگذاری مجدد دوباره کلیک کنید — تغییرات محلی پاک می‌شود");
                return;
              }
              reloadAfterConflictRef.current = false;
              void reloadServerDraft({ force: true });
            }}
          >
            بارگذاری مجدد از سرور
          </Button>
        </div>
      ) : null}

      <div className="flex min-h-0 flex-1 flex-col gap-3 xl:flex-row">
        <HeroSlideRail
          draftSaveLabel={draftSaveLabel}
          onOpenDock={() => setWorkspaceMode("dock")}
        />

        <section className="flex min-h-0 min-w-0 flex-1 flex-col gap-3">
          {project.previewDevice === "mobile" && activeSlide && !activeSlide.isPlaceholder ? (
            <div className="rounded-2xl border border-[#E8E8E8] bg-card p-3 shadow-sm">
              <MobilePresetPicker
                activeMobilePreset={activeMobilePreset}
                slideId={activeSlide.id}
              />
            </div>
          ) : null}

          <div className="flex min-h-0 flex-1 flex-col overflow-auto rounded-[1.5rem] bg-[linear-gradient(165deg,#ececec,#f7f7f7)] p-3 shadow-sm ring-1 ring-inset ring-[#E0E0E0] sm:p-4">
            <div
              className="mx-auto w-full transition-all duration-300"
              style={{ width: frameWidth, maxWidth: "100%" }}
            >
              <div style={{ aspectRatio: frameAspect }} className="w-full overflow-hidden rounded-2xl">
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

        <aside className="flex min-h-0 w-full shrink-0 flex-col overflow-hidden rounded-[1.5rem] border border-[#E8E8E8] bg-card shadow-sm xl:w-[min(24rem,34vw)]">
          <div className="shrink-0 border-b border-[#E8E8E8] px-3 py-2">
            <p className="text-xs font-bold text-[#5E5F5E]">
              {project.previewDevice === "mobile" ? "ویرایش · موبایل (متن و CTA)" : "ویرایش اسلاید"}
            </p>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-3">
            <HeroSettingsSidebar />
          </div>
        </aside>
      </div>
    </div>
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
