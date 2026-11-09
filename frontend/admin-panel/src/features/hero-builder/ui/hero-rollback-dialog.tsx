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

import { rollbackHeroToRevision } from "../lib/hero-publication-api";
import { heroPublicationErrorMessageFa } from "../lib/hero-publication-errors";
import {
  acquireHeroDraftMutation,
  releaseHeroDraftMutation,
} from "../lib/hero-draft-mutation-lock";
import type { HeroRevisionSummaryDto } from "../lib/hero-publication-types";

export function HeroRollbackDialog({
  open,
  onOpenChange,
  target,
  currentPublishedRevisionId,
  onRolledBack,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  target: HeroRevisionSummaryDto | null;
  currentPublishedRevisionId: string | null;
  onRolledBack: () => void | Promise<void>;
}) {
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [pending, setPending] = useState(false);

  if (!target) return null;

  async function handleStepUp(stepUpToken: string) {
    if (!target || !currentPublishedRevisionId) {
      toast.error("نسخهٔ منتشرشده مشخص نیست.");
      return;
    }
    if (pending) return;
    if (!acquireHeroDraftMutation("publication")) {
      toast.error("عملیات دیگری در حال انجام است — لطفاً صبر کنید.");
      return;
    }
    setPending(true);
    let publicationCommitted = false;
    try {
      await rollbackHeroToRevision(
        {
          revision_id: target.id,
          expected_current_revision_id: currentPublishedRevisionId,
        },
        stepUpToken,
      );
      publicationCommitted = true;
      setStepUpOpen(false);
      onOpenChange(false);
      await onRolledBack();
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
        <DialogContent data-testid="hero-studio-rollback-dialog">
          <DialogHeader>
            <DialogTitle>بازگشت به نسخهٔ قبلی</DialogTitle>
            <DialogDescription>
              انتشار فعلی در DB جایگزین می‌شود. اگر نسخهٔ زنده عوض شده باشد، عملیات متوقف می‌شود.
            </DialogDescription>
          </DialogHeader>
          <p className="text-[11px] font-bold leading-relaxed text-[#1A1A1A]">
            هدف: <span className="font-mono" dir="ltr">{target.id}</span>
            {target.publish_comment ? ` — ${target.publish_comment}` : ""}
          </p>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              انصراف
            </Button>
            <Button
              type="button"
              variant="outline"
              data-testid="hero-studio-rollback-confirm"
              disabled={pending}
              onClick={() => setStepUpOpen(true)}
            >
              تأیید با PIN
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <StepUpDialog
        open={stepUpOpen}
        onOpenChange={setStepUpOpen}
        actionPending={pending}
        title="تأیید بازگشت نسخه"
        description="PIN مدیر برای بازگشت نسخهٔ منتشرشده در پایگاه داده."
        onVerified={(token) => void handleStepUp(token)}
      />
    </>
  );
}
