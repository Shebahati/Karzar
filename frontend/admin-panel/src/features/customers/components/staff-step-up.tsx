"use client";

import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { env } from "@/config/env";
import { ApiError } from "@/lib/api-client";
import { stepUpPinSchema } from "@/lib/validation";
import { catalogService } from "@/services/catalog";

/** Use the existing PIN endpoint, without putting PIN or one-time token in query cache. */
export function StaffStepUp({ open, onClose, description, onVerified }: {
  open: boolean;
  onClose: () => void;
  description: string;
  onVerified: (token: string) => Promise<void>;
}) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const busy = useRef(false);

  async function confirm() {
    if (busy.current || env.USE_MOCK) return;
    const parsed = stepUpPinSchema.safeParse(pin);
    if (!parsed.success) { setError("کد امنیتی معتبر وارد کنید."); return; }
    busy.current = true;
    setPending(true);
    setError("");
    setPin("");
    try {
      const result = await catalogService.verifyPin(parsed.data);
      if (typeof result.secure_token !== "string" || !result.secure_token.trim()) throw new Error("INVALID_TOKEN");
      await onVerified(result.secure_token);
    } catch (err) {
      setError(err instanceof ApiError && err.code === "RATE_LIMITED"
        ? "تعداد تلاش زیاد است. کمی بعد دوباره تلاش کنید."
        : "تأیید کد امنیتی ناموفق بود.");
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  function close() {
    if (busy.current) return;
    setPin("");
    setError("");
    onClose();
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (!next) close(); }}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>تأیید هویت مرحله دوم</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <label className="grid gap-2 text-sm font-medium">
          کد امنیتی (PIN)
          <Input type="password" dir="ltr" autoComplete="one-time-code" inputMode="numeric"
            maxLength={12} value={pin} disabled={pending} onChange={(event) => setPin(event.target.value.replace(/\D/g, ""))}
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void confirm(); } }} />
        </label>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <div className="flex gap-2">
          <Button type="button" disabled={pending} onClick={() => void confirm()}>تأیید و ادامه</Button>
          <Button type="button" variant="outline" disabled={pending} onClick={close}>انصراف</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
