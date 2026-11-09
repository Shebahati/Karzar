"use client";

import { useState } from "react";
import { toast } from "sonner";

import { StepUpDialog } from "@/components/step-up-dialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";

import { publishHeroFromDraft } from "../lib/hero-publication-api";
import { heroPublicationErrorMessageFa } from "../lib/hero-publication-errors";
import {
  acquireHeroDraftMutation,
  releaseHeroDraftMutation,
} from "../lib/hero-draft-mutation-lock";

export function HeroPublishDialog({
  open,
  onOpenChange,
  publishedRevisionId,
  draftSummary,
  onPublished,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  publishedRevisionId: string | null;
  draftSummary: string;
  onPublished: () => void | Promise<void>;
}) {
  const [comment, setComment] = useState("");
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [pending, setPending] = useState(false);

  async function handleStepUp(stepUpToken: string) {
    if (pending) return;
    if (!acquireHeroDraftMutation("publication")) {
      toast.error("عملیات دیگری در حال انجام است — لطفاً صبر کنید.");
      return;
    }
    setPending(true);
    let publicationCommitted = false;
    try {
      await publishHeroFromDraft(
        {
          expected_parent_revision_id: publishedRevisionId,
          publish_comment: comment.trim() || null,
        },
        stepUpToken,
      );
      publicationCommitted = true;
      setStepUpOpen(false);
      onOpenChange(false);
      setComment("");
      await onPublished();
    } catch (err) {
      toast.error(heroPublicationErrorMessageFa(err));
    } finally {
      setPending(false);
      if (!publicationCommitted) {
        releaseHeroDraftMutation("publication");
      }
    }
  }

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent data-testid="hero-studio-publish-dialog">
          <DialogHeader>
            <DialogTitle>تأیید انتشار در پایگاه داده</DialogTitle>
            <DialogDescription>
              پیش‌نویس با revision منتشرشدهٔ فعلی مقایسه می‌شود. انتشار موفق، revision منتشرشده را در
              API به‌روز می‌کند؛ فروشگاه API-read پس از تازه‌سازی کش همان نسخه را می‌خواند (پیش‌نویس
              ذخیره‌شدهٔ بدون انتشار روی سایت نیست).
            </DialogDescription>
          </DialogHeader>
          <dl className="space-y-2 rounded-xl bg-[#FAFAFA] p-3 text-[11px] font-bold text-[#1A1A1A]">
            <div className="flex justify-between gap-2">
              <dt className="text-[#5E5F5E]">منتشرشده</dt>
              <dd className="font-mono" dir="ltr">
                {publishedRevisionId ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="text-[#5E5F5E]">پیش‌نویس</dt>
              <dd className="mt-1 leading-relaxed">{draftSummary}</dd>
            </div>
          </dl>
          <Field label="توضیح انتشار (اختیاری)">
            <Textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              rows={3}
              maxLength={2000}
              placeholder="خلاصهٔ تغییر برای تاریخچه…"
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              انصراف
            </Button>
            <Button
              type="button"
              className="bg-[#D02327] hover:bg-[#B81E22]"
              data-testid="hero-studio-publish-confirm"
              disabled={pending}
              onClick={() => setStepUpOpen(true)}
            >
              ادامه با تأیید مرحله‌دوم
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <StepUpDialog
        open={stepUpOpen}
        onOpenChange={setStepUpOpen}
        actionPending={pending}
        title="تأیید انتشار هیرو"
        description="برای ثبت نسخهٔ جدید در پایگاه داده، PIN مدیر را وارد کنید."
        onVerified={(token) => void handleStepUp(token)}
      />
    </>
  );
}
