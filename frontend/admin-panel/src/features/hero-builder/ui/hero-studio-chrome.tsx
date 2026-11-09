"use client";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { useHeroBuilderStore } from "@/entities/hero";
import type { DraftSaveState } from "../lib/use-server-hero-draft";
import { isHeroPublicationUiEnabled } from "../lib/hero-publication-config";
import { HERO_PUBLISH_DISABLED_EXPLANATION_FA } from "../lib/hero-published-api";
import {
  isServerRebornFiveDraftMode,
  REBORN_FIVE_CONTRACT_HINT_FA,
} from "../lib/reborn-five-contract";
import {
  DRAFT_SAVE_BLOCK_MESSAGES_FA,
  type DraftSaveBlockReason,
} from "../lib/draft-post-publication-safety";

export function HeroStudioToolbar({
  mode,
  draftSave,
  canSaveDraft,
  onSaveDraft,
  onPublishClick,
  canPublish,
}: {
  mode: "edit" | "dock";
  draftSave: DraftSaveState;
  canSaveDraft: boolean;
  onSaveDraft: () => void;
  onPublishClick?: () => void;
  canPublish?: boolean;
}) {
  const publicationUi = isHeroPublicationUiEnabled();
  const store = useHeroBuilderStore();
  const { project } = store;
  const contractLocked = isServerRebornFiveDraftMode();

  return (
    <header
      className="rounded-2xl border border-[#E8E8E8] bg-card px-4 py-3 shadow-sm"
      data-testid="hero-studio-toolbar"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-black text-[#1A1A1A]">استودیو هیرو</h1>
          <p className="text-[11px] font-bold text-[#5E5F5E]">
            {mode === "dock"
              ? "مدیریت داک پاور — ذخیرهٔ پیش‌نویس از اینجا هم در دسترس است"
              : "ویرایش کمپین پنج‌اسلایدی (reborn-5@v1)"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {mode === "edit" ? (
            <>
              <div
                className="flex rounded-xl bg-[#F5F5F5] p-1"
                data-testid="hero-preview-device-switch"
              >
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
            </>
          ) : null}
          <Button
            type="button"
            size="sm"
            className="bg-[#D02327] hover:bg-[#B81E22]"
            data-testid="hero-studio-save-draft"
            disabled={!canSaveDraft || draftSave === "saving"}
            onClick={onSaveDraft}
          >
            {draftSave === "saving" ? "در حال ذخیره…" : "ذخیرهٔ پیش‌نویس"}
          </Button>
          {publicationUi ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              data-testid="hero-studio-publish-active"
              disabled={!canPublish}
              onClick={onPublishClick}
            >
              انتشار (پایگاه داده)
            </Button>
          ) : (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled
              data-testid="hero-studio-publish-disabled"
              title={HERO_PUBLISH_DISABLED_EXPLANATION_FA}
            >
              انتشار (غیرفعال)
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}

export function HeroStudioContractNote() {
  if (!isServerRebornFiveDraftMode()) return null;
  return (
    <div
      role="note"
      className="rounded-2xl border border-[#E8E8E8] bg-white px-4 py-2 text-[11px] font-bold leading-relaxed text-[#5E5F5E]"
    >
      {REBORN_FIVE_CONTRACT_HINT_FA}
    </div>
  );
}

export function HeroStudioPostPublicationBanner({
  reason,
  confirmPending,
  onRequestDiscard,
  onConfirmDiscard,
  onCancelDiscard,
}: {
  reason: DraftSaveBlockReason;
  confirmPending: boolean;
  onRequestDiscard: () => void;
  onConfirmDiscard: () => void;
  onCancelDiscard: () => void;
}) {
  return (
    <div
      role="alert"
      data-testid="hero-studio-post-publication-save-block"
      className="rounded-2xl border border-[#D02327]/35 bg-[#FFF5F5] px-4 py-3 text-xs font-bold leading-relaxed text-[#B81E22]"
    >
      <p>{DRAFT_SAVE_BLOCK_MESSAGES_FA[reason]}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {!confirmPending ? (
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
    </div>
  );
}

export function HeroStudioDraftConflictBanner({ onReloadClick }: { onReloadClick: () => void }) {
  return (
    <div
      role="alert"
      data-testid="hero-studio-draft-conflict"
      className="rounded-2xl border border-amber-400/80 bg-amber-50 px-4 py-3 text-xs font-bold leading-relaxed text-amber-950"
    >
      نسخهٔ پیش‌نویس روی سرور جدیدتر است. بارگذاری مجدد، تغییرات محلی را حذف می‌کند.
      <Button type="button" size="sm" variant="outline" className="ms-2" onClick={onReloadClick}>
        بارگذاری مجدد از سرور
      </Button>
    </div>
  );
}
