"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { env } from "@/config/env";
import { customersKeys } from "@/features/customers/queries";
import { StaffStepUp } from "./staff-step-up";
import { catalogManagers } from "@/services/catalog-managers";
import type { CustomerDetail } from "@/types/customer";

export function CatalogManagerStatus({ customer }: { customer: CustomerDetail }) {
  const client = useQueryClient();
  const [action, setAction] = useState<{ active: boolean; revokeOnly: boolean } | null>(null);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);

  async function save(token: string) {
    if (!action || customer.role !== "catalog_manager") return;
    setMessage("");
    setFailed(false);
    try {
      const updated = await catalogManagers.setStatus(customer.id, action.active, token);
      client.setQueryData<CustomerDetail>(customersKeys.detail(customer.id), (previous) =>
        previous?.role === "catalog_manager" ? { ...previous, is_active: updated.is_active } : previous);
      await client.invalidateQueries({ queryKey: customersKeys.all });
      setMessage(action.revokeOnly ? "نشست‌های قبلی لغو شدند." : "وضعیت حساب تغییر کرد و نشست‌های قبلی لغو شدند.");
    } catch {
      setFailed(true);
      setMessage("عملیات ناموفق بود. وضعیت حساب را دوباره بررسی کنید.");
    } finally {
      setAction(null);
    }
  }

  return (
    <section className="mx-auto max-w-xl space-y-4">
      <Link href="/customers" className="text-sm font-medium text-primary">بازگشت به حساب‌ها</Link>
      <h1 className="admin-page-title">مدیریت حساب مدیر کاتالوگ</h1>
      <div className="space-y-4 rounded-xl border bg-card p-5">
        <p className="font-bold">{customer.full_name ?? "بدون نام"}</p>
        <p dir="ltr" className="text-sm text-muted-foreground text-start">{customer.phone}</p>
        <p>وضعیت حساب: <strong>{customer.is_active ? "فعال" : "غیرفعال"}</strong></p>
        <p className="text-sm text-muted-foreground">فعال بودن حساب مستقل از مجوز سراسری نقش است. تغییر وضعیت، نشست‌های قبلی را لغو می‌کند.</p>
        <div className="flex flex-wrap gap-2">
          <Button type="button" disabled={env.USE_MOCK || action !== null}
            onClick={() => setAction({ active: !customer.is_active, revokeOnly: false })}>
            {customer.is_active ? "غیرفعال‌سازی حساب" : "فعال‌کردن حساب"}
          </Button>
          <Button type="button" variant="outline" disabled={env.USE_MOCK || action !== null}
            onClick={() => setAction({ active: customer.is_active, revokeOnly: true })}>لغو نشست‌ها</Button>
          <Button asChild variant="outline"><Link href={"/audit-logs?entity_type=user&entity_id=" + customer.id}>گزارش ممیزی</Link></Button>
        </div>
        {message && <p role={failed ? "alert" : "status"} className={failed ? "text-sm text-destructive" : "text-sm"}>{message}</p>}
      </div>
      {action && <StaffStepUp open onClose={() => setAction(null)}
        description={action.revokeOnly ? "لغو همه نشست‌های حساب بدون تغییر وضعیت؛ کد امنیتی را وارد کنید." :
          "تغییر وضعیت حساب و لغو نشست‌های قبلی؛ کد امنیتی را وارد کنید."}
        onVerified={save} />}
    </section>
  );
}
