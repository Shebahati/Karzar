"use client";

import type { DraftLoadState, DraftSaveState } from "../lib/use-server-hero-draft";
import type { PublishedSummaryState } from "../lib/use-hero-published-summary";
import type { HeroServerValidationState } from "../lib/use-hero-server-validation";
import { isHeroPublicationUiEnabled } from "../lib/hero-publication-config";
import {
  HERO_PREVIEW_APPROXIMATION_FA,
  HERO_PUBLISH_DISABLED_EXPLANATION_FA,
  HERO_PUBLISH_UI_TEST_ENV_FA,
  STOREFRONT_STATIC_HERO_JSON_FA,
} from "../lib/hero-published-api";
import type { HeroProjectIssue } from "@/entities/hero";
import { cn } from "@/lib/utils";

function formatPublishedAt(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("fa-IR", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export function HeroStudioStatusPanel({
  draftLoad,
  draftSave,
  dirty,
  issues,
  publishedState,
  serverValidation,
}: {
  draftLoad: DraftLoadState;
  draftSave: DraftSaveState;
  dirty: boolean;
  issues: HeroProjectIssue[];
  publishedState: PublishedSummaryState;
  serverValidation?: HeroServerValidationState;
}) {
  return (
    <div className="flex flex-col gap-2">
      <DraftStatusBadges
        draftLoad={draftLoad}
        draftSave={draftSave}
        dirty={dirty}
        issues={issues}
        serverValidation={serverValidation}
      />

      <PublishedSummaryCard state={publishedState} />

      <div
        role="note"
        className="rounded-2xl border border-amber-300/90 bg-amber-50 px-4 py-3 text-[11px] font-bold leading-relaxed text-amber-950"
      >
        {STOREFRONT_STATIC_HERO_JSON_FA}
      </div>

      <div
        role="note"
        className="rounded-2xl border border-[#E8E8E8] bg-[#FAFAFA] px-4 py-3 text-[11px] font-bold leading-relaxed text-[#5E5F5E]"
      >
        {HERO_PREVIEW_APPROXIMATION_FA}
      </div>

      <div
        role="status"
        className="rounded-2xl border border-[#E8E8E8] bg-white px-4 py-3 text-[11px] font-bold leading-relaxed text-[#1A1A1A]"
      >
        {isHeroPublicationUiEnabled()
          ? HERO_PUBLISH_UI_TEST_ENV_FA
          : HERO_PUBLISH_DISABLED_EXPLANATION_FA}
      </div>
    </div>
  );
}

function DraftStatusBadges({
  draftLoad,
  draftSave,
  dirty,
  issues,
  serverValidation,
}: {
  draftLoad: DraftLoadState;
  draftSave: DraftSaveState;
  dirty: boolean;
  issues: HeroProjectIssue[];
  serverValidation?: HeroServerValidationState;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#E8E8E8] bg-card px-3 py-2 shadow-sm">
      {draftLoad === "loading" ? (
        <Badge tone="muted">در حال بارگذاری پیش‌نویس…</Badge>
      ) : null}
      {draftLoad === "error" ? <Badge tone="danger">خطا در بارگذاری پیش‌نویس</Badge> : null}
      {draftLoad === "ready" && dirty ? <Badge tone="warn">تغییرات ذخیره‌نشده</Badge> : null}
      {draftLoad === "ready" && !dirty && draftSave === "saved" ? (
        <Badge tone="ok">پیش‌نویس ذخیره شد</Badge>
      ) : null}
      {draftSave === "saving" ? <Badge tone="muted">در حال ذخیره…</Badge> : null}
      {draftSave === "conflict" ? <Badge tone="danger">تعارض نسخه (ETag)</Badge> : null}
      {draftSave === "invalid" ? <Badge tone="danger">خطای اعتبارسنجی سرور</Badge> : null}
      {draftSave === "error" ? <Badge tone="danger">ذخیره ناموفق</Badge> : null}
      {issues.length ? (
        <Badge tone="danger">
          {issues.length} مورد اعتبارسنجی
        </Badge>
      ) : draftLoad === "ready" ? (
        <Badge tone="ok">اعتبارسنجی محلی OK</Badge>
      ) : null}
      {serverValidation?.status === "checking" ? (
        <Badge tone="muted">اعتبارسنجی سرور…</Badge>
      ) : null}
      {serverValidation?.status === "valid" ? <Badge tone="ok">اعتبارسنجی سرور OK</Badge> : null}
      {serverValidation?.status === "invalid" ? (
        <Badge tone="danger">رد اعتبارسنجی سرور</Badge>
      ) : null}
      {serverValidation?.status === "error" ? (
        <Badge tone="danger">خطای اعتبارسنجی سرور</Badge>
      ) : null}
      {serverValidation?.status === "stale" ? (
        <Badge tone="warn">اعتبارسنجی قدیمی — در حال به‌روزرسانی</Badge>
      ) : null}
    </div>
  );
}

function PublishedSummaryCard({ state }: { state: PublishedSummaryState }) {
  return (
    <section
      aria-label="نسخه منتشرشده (فقط خواندنی)"
      className="rounded-2xl border border-[#E8E8E8] bg-card px-4 py-3 shadow-sm"
    >
      <h3 className="text-[11px] font-black text-[#1A1A1A]">وضعیت انتشار در پایگاه داده</h3>
      <p className="mt-1 text-[10px] font-bold leading-relaxed text-[#5E5F5E]">
        خلاصهٔ revision منتشرشده در API (فقط خواندنی). فروشگاه API-read پس از انتشار و تازه‌سازی کش
        همین revision را می‌خواند؛ پیش‌نویس جاری تا انتشار روی سایت اعمال نمی‌شود.
      </p>
      {state.status === "loading" || state.status === "idle" ? (
        <p className="mt-2 text-[10px] text-[#5E5F5E]">در حال دریافت…</p>
      ) : null}
      {state.status === "unavailable" ? (
        <p className="mt-2 text-[10px] font-bold text-[#5E5F5E]">
          {state.reason === "mock"
            ? "حالت mock — خلاصه API در دسترس نیست."
            : "خلاصه منتشرشده در دسترس نیست (خطا یا بدون داده)."}
        </p>
      ) : null}
      {state.status === "ready" ? (
        <dl className="mt-3 grid gap-1.5 text-[10px] font-bold text-[#1A1A1A] sm:grid-cols-2">
          <Row label="revision" value={state.summary.revisionShort} />
          <Row label="etag" value={state.summary.etagShort} dir="ltr" />
          <Row label="profile" value={state.summary.profile} dir="ltr" />
          <Row label="schema" value={String(state.summary.schemaVersion)} />
          <Row label="منتشر" value={formatPublishedAt(state.summary.publishedAt)} />
          <Row
            label="توضیح"
            value={state.summary.publishComment ?? "—"}
            className="sm:col-span-2"
          />
          <Row label="اسلاید فعال" value={`${state.summary.activeSlideCount}/${state.summary.slideCount}`} />
          {state.summary.packSha256Short ? (
            <Row label="pack sha" value={state.summary.packSha256Short} dir="ltr" className="sm:col-span-2" />
          ) : null}
        </dl>
      ) : null}
    </section>
  );
}

function Row({
  label,
  value,
  dir,
  className,
}: {
  label: string;
  value: string;
  dir?: "ltr" | "rtl";
  className?: string;
}) {
  return (
    <div className={cn("flex gap-2", className)}>
      <dt className="shrink-0 text-[#5E5F5E]">{label}</dt>
      <dd className="min-w-0 truncate font-mono text-[10px]" dir={dir}>
        {value}
      </dd>
    </div>
  );
}

function Badge({
  children,
  tone,
}: {
  children: React.ReactNode;
  tone: "ok" | "warn" | "danger" | "muted";
}) {
  return (
    <span
      className={cn(
        "rounded-lg px-2 py-0.5 text-[10px] font-bold",
        tone === "ok" && "bg-emerald-500/15 text-emerald-900",
        tone === "warn" && "bg-amber-500/15 text-amber-800",
        tone === "danger" && "bg-[#D02327]/12 text-[#D02327]",
        tone === "muted" && "bg-[#F5F5F5] text-[#5E5F5E]",
      )}
    >
      {children}
    </span>
  );
}
