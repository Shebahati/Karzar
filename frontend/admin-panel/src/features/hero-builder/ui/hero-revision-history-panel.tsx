"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { HeroRevisionsState } from "../lib/use-hero-revisions";
import type { HeroRevisionSummaryDto } from "../lib/hero-publication-types";
import { isHeroPublicationUiEnabled } from "../lib/hero-publication-config";

function formatWhen(iso: string): string {
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(
      new Date(iso),
    );
  } catch {
    return iso;
  }
}

function shortId(id: string): string {
  return id.length > 12 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id;
}

export function HeroRevisionHistoryPanel({
  state,
  publishedRevisionId,
  onReload,
  onRequestRollback,
  rollbackBlocked,
}: {
  state: HeroRevisionsState;
  publishedRevisionId: string | null;
  onReload: () => void;
  onRequestRollback: (revision: HeroRevisionSummaryDto) => void;
  rollbackBlocked?: boolean;
}) {
  const uiEnabled = isHeroPublicationUiEnabled();

  return (
    <section
      aria-label="تاریخچه نسخه‌های هیرو"
      className="rounded-2xl border border-[#E8E8E8] bg-card px-4 py-3 shadow-sm"
      data-testid="hero-studio-revision-history"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[11px] font-black text-[#1A1A1A]">تاریخچه انتشار</h3>
        <Button type="button" size="sm" variant="ghost" className="h-7 text-[10px]" onClick={onReload}>
          به‌روزرسانی
        </Button>
      </div>
      {state.status === "loading" || state.status === "idle" ? (
        <p className="mt-2 text-[10px] text-[#5E5F5E]">در حال بارگذاری…</p>
      ) : null}
      {state.status === "error" ? (
        <p className="mt-2 text-[10px] font-bold text-[#D02327]">{state.message}</p>
      ) : null}
      {state.status === "ready" ? (
        <ol className="mt-2 flex max-h-48 flex-col gap-1.5 overflow-y-auto">
          {state.items.map((item) => {
            const live = publishedRevisionId === item.id;
            return (
              <li
                key={item.id}
                className={cn(
                  "rounded-xl border px-2.5 py-2 text-[10px]",
                  live ? "border-[#D02327]/40 bg-[#D02327]/5" : "border-[#E8E8E8] bg-[#FAFAFA]",
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-bold" dir="ltr">
                    {shortId(item.id)}
                  </span>
                  <span className="text-[#5E5F5E]">{formatWhen(item.created_at)}</span>
                </div>
                {item.publish_comment ? (
                  <p className="mt-1 font-bold text-[#1A1A1A]">{item.publish_comment}</p>
                ) : (
                  <p className="mt-1 text-[#5E5F5E]">بدون توضیح انتشار</p>
                )}
                <RevisionRowActions
                  live={live}
                  uiEnabled={uiEnabled}
                  rollbackBlocked={rollbackBlocked}
                  onRollback={() => onRequestRollback(item)}
                />
              </li>
            );
          })}
        </ol>
      ) : null}
    </section>
  );
}

function RevisionRowActions({
  live,
  uiEnabled,
  rollbackBlocked,
  onRollback,
}: {
  live: boolean;
  uiEnabled: boolean;
  rollbackBlocked?: boolean;
  onRollback: () => void;
}) {
  if (live) {
    return (
      <span className="mt-1 inline-block rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[9px] font-bold text-emerald-900">
        منتشرشده در DB
      </span>
    );
  }
  return (
    <Button
      type="button"
      size="sm"
      variant="outline"
      className="mt-1 h-7 text-[9px]"
      disabled={!uiEnabled || rollbackBlocked}
      data-testid="hero-studio-rollback-revision"
      onClick={onRollback}
    >
      بازگشت به این نسخه
    </Button>
  );
}
