"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { env } from "@/config/env";
import { customersKeys } from "@/features/customers/queries";
import { StaffStepUp } from "@/features/customers/components/staff-step-up";
import { catalogManagers, validCatalogManagerCreate } from "@/services/catalog-managers";

export default function NewCatalogManagerPage() {
  const router = useRouter();
  const client = useQueryClient();
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPin, setShowPin] = useState(false);
  const [error, setError] = useState("");

  function requestCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (showPin || env.USE_MOCK) return;
    if (password !== confirm || !validCatalogManagerCreate({ phone_number: phone.trim(), full_name: name, password })) {
      setError("نام، شماره موبایل و رمز معتبر (حداقل ۸ کاراکتر و حداکثر ۷۲ بایت) وارد کنید؛ رمزها باید یکسان باشند.");
      return;
    }
    setError("");
    setShowPin(true);
  }

  async function save(token: string) {
    const payload = { phone_number: phone.trim(), full_name: name, password };
    setPassword("");
    setConfirm("");
    try {
      const created = await catalogManagers.create(payload, token);
      await client.invalidateQueries({ queryKey: customersKeys.all });
      router.push("/customers/" + created.id);
    } catch {
      setError("ساخت حساب ناموفق بود. شماره موبایل و مجوز مدیر را بررسی کنید.");
    } finally {
      setShowPin(false);
    }
  }

  return (
    <section className="mx-auto max-w-xl space-y-4">
      <Link href="/customers" className="text-sm font-medium text-primary">بازگشت به حساب‌ها</Link>
      <h1 className="admin-page-title">ساخت حساب مدیر کاتالوگ</h1>
      <p className="text-sm text-muted-foreground">حساب جدید غیرفعال ساخته می‌شود؛ نقش به‌صورت ثابت مدیر کاتالوگ است.</p>
      {env.USE_MOCK ? <p role="status">ساخت حساب در حالت آزمایشی در دسترس نیست.</p> : (
        <form className="space-y-4 rounded-xl border bg-card p-5" onSubmit={requestCreate}>
          <fieldset className="space-y-4" disabled={showPin}>
            <label className="grid gap-2 text-sm">نام و نام خانوادگی<Input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} /></label>
            <label className="grid gap-2 text-sm">شماره موبایل<Input required dir="ltr" inputMode="tel" autoComplete="off" maxLength={11} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
            <label className="grid gap-2 text-sm">رمز عبور<Input required type="password" dir="ltr" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            <label className="grid gap-2 text-sm">تکرار رمز عبور<Input required type="password" dir="ltr" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></label>
          </fieldset>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <Button type="submit" disabled={showPin}>ساخت حساب غیرفعال</Button>
        </form>
      )}
      {showPin && <StaffStepUp open={showPin} onClose={() => setShowPin(false)}
        description="برای ایجاد حساب محدود، کد امنیتی مدیر اصلی را وارد کنید." onVerified={save} />}
    </section>
  );
}
