"use client";

import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StepUpDialog } from "@/components/step-up-dialog";
import { useBrands } from "@/features/catalog/queries";
import { ApiError } from "@/lib/api-client";
import {
  buildPreviewCsv,
  conflictReasonFa,
  downloadTextFile,
  filterPreviewLines,
  isInteractionGenerationCurrent,
  lineStatusFa,
  moneyDiff,
  previewMatchesForm,
  sumMoneyStrings,
  validatePercentAmount,
  type PreviewFilter,
} from "@/lib/brand-bulk-pricing-utils";
import { brandBulkPricingService } from "@/services/brand-bulk-pricing";
import { formatNumber, formatToman, toPersianDigits } from "@/lib/utils";
import type {
  BrandBulkAdjustmentDirection,
  BrandBulkPricingPreview,
} from "@/types/brand-bulk-pricing";

const PAGE_SIZE = 50;
const MODE = "percent" as const;

function apiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message || fallback;
  return fallback;
}

export default function BrandBulkPricingPage() {
  const queryClient = useQueryClient();
  const { data: brands = [] } = useBrands();
  const [brandId, setBrandId] = useState<string>("");
  const [direction, setDirection] = useState<BrandBulkAdjustmentDirection>("increase");
  const [amount, setAmount] = useState("10");
  const [preview, setPreview] = useState<BrandBulkPricingPreview | null>(null);
  const [confirmedOperationId, setConfirmedOperationId] = useState<number | null>(null);
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [lineFilter, setLineFilter] = useState<PreviewFilter>("all");
  const [page, setPage] = useState(0);
  const interactionGenerationRef = useRef(0);

  const bumpInteractionGeneration = () => {
    interactionGenerationRef.current += 1;
  };

  const amountValidation = useMemo(
    () => validatePercentAmount(amount, direction),
    [amount, direction],
  );

  const normalizedAmount = amountValidation.ok ? amountValidation.normalized : "";

  const previewIsFresh = useMemo(() => {
    if (!preview || !brandId || !amountValidation.ok) return false;
    return previewMatchesForm(preview, brandId, direction, normalizedAmount);
  }, [preview, brandId, direction, normalizedAmount, amountValidation.ok]);

  const historyQuery = useQuery({
    queryKey: ["brand-bulk-pricing", "history", brandId],
    queryFn: () =>
      brandBulkPricingService.listOperations({
        brand_id: brandId ? Number(brandId) : undefined,
        limit: 20,
      }),
  });

  const activeConfirmedOperationId = previewIsFresh ? confirmedOperationId : null;

  const previewMutation = useMutation({
    mutationFn: async () => {
      if (!amountValidation.ok) {
        throw new Error(amountValidation.message);
      }
      const capturedGeneration = interactionGenerationRef.current;
      const data = await brandBulkPricingService.preview({
        brand_id: Number(brandId),
        mode: MODE,
        direction,
        amount: amountValidation.normalized,
      });
      if (!isInteractionGenerationCurrent(capturedGeneration, interactionGenerationRef.current)) {
        throw new Error("__stale_request");
      }
      return { data, capturedGeneration };
    },
    onSuccess: ({ data, capturedGeneration }) => {
      if (!isInteractionGenerationCurrent(capturedGeneration, interactionGenerationRef.current)) {
        return;
      }
      setPreview(data);
      setConfirmedOperationId(null);
      setLineFilter("all");
      setPage(0);
      toast.success("پیش‌نمایش آماده است");
    },
    onError: (error) => {
      if (error instanceof Error && error.message === "__stale_request") return;
      if (error instanceof Error && error.message !== "__stale_request") {
        toast.error(error.message);
        return;
      }
      toast.error(apiErrorMessage(error, "خطا در پیش‌نمایش"));
    },
  });

  const confirmMutation = useMutation({
    mutationFn: async () => {
      if (!preview || !previewIsFresh) throw new Error("پیش‌نمایش منقضی شده — دوباره پیش‌نمایش بگیرید.");
      const capturedGeneration = interactionGenerationRef.current;
      const op = await brandBulkPricingService.confirm({
        brand_id: preview.brand_id,
        mode: preview.mode,
        direction: preview.direction,
        amount: preview.amount,
        manifest_sha256: preview.manifest_sha256,
      });
      if (!isInteractionGenerationCurrent(capturedGeneration, interactionGenerationRef.current)) {
        throw new Error("__stale_request");
      }
      return { op, capturedGeneration };
    },
    onSuccess: ({ op, capturedGeneration }) => {
      if (!isInteractionGenerationCurrent(capturedGeneration, interactionGenerationRef.current)) {
        return;
      }
      setConfirmedOperationId(op.id);
      toast.success("عملیات تأیید شد — برای اعمال نهایی گام تأیید امنیتی لازم است");
      void queryClient.invalidateQueries({ queryKey: ["brand-bulk-pricing"] });
    },
    onError: (error) => {
      if (error instanceof Error && error.message === "__stale_request") return;
      toast.error(apiErrorMessage(error, "خطا در تأیید عملیات"));
    },
  });

  const applyMutation = useMutation({
    mutationFn: (stepUpToken: string) => {
      if (!activeConfirmedOperationId || !previewIsFresh) {
        throw new Error("پیش‌نمایش یا تأیید منقضی شده است");
      }
      const key = `bbp-ui-${String(activeConfirmedOperationId)}-${preview?.manifest_sha256 ?? ""}`;
      return brandBulkPricingService.apply(activeConfirmedOperationId, stepUpToken, key);
    },
    onSuccess: (result) => {
      toast.success(`${toPersianDigits(result.applied_count)} قیمت به‌روزرسانی شد`);
      setPreview(null);
      setConfirmedOperationId(null);
      void queryClient.invalidateQueries({ queryKey: ["brand-bulk-pricing"] });
    },
    onError: (error) => {
      const message = apiErrorMessage(
        error,
        "اعمال ناموفق — پرچم سرور (BRAND_BULK_PRICE_APPLY_ENABLED) یا گام تأیید را بررسی کنید",
      );
      toast.error(message);
    },
  });

  const selectedBrandName = useMemo(
    () => brands.find((b) => String(b.id) === brandId)?.name ?? "—",
    [brands, brandId],
  );

  const filteredLines = useMemo(() => {
    if (!preview) return [];
    return filterPreviewLines(preview.lines, lineFilter);
  }, [preview, lineFilter]);

  const pageCount = Math.max(1, Math.ceil(filteredLines.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount - 1);
  const pageLines = filteredLines.slice(safePage * PAGE_SIZE, safePage * PAGE_SIZE + PAGE_SIZE);

  const financialSummary = useMemo(() => {
    if (!preview) return null;
    const pending = preview.lines.filter((line) => line.line_status === "pending");
    const oldSum = sumMoneyStrings(pending.map((line) => line.old_base_price));
    const newSum = sumMoneyStrings(pending.map((line) => line.new_base_price));
    const delta = moneyDiff(newSum, oldSum);
    return { oldSum, newSum, delta, count: pending.length };
  }, [preview]);

  const handleBrandChange = (value: string) => {
    bumpInteractionGeneration();
    setBrandId(value);
    setPreview(null);
    setConfirmedOperationId(null);
  };

  const handleDirectionChange = (value: BrandBulkAdjustmentDirection) => {
    bumpInteractionGeneration();
    setDirection(value);
    setPreview(null);
    setConfirmedOperationId(null);
  };

  const handleAmountChange = (value: string) => {
    bumpInteractionGeneration();
    setAmount(value);
    setPreview(null);
    setConfirmedOperationId(null);
  };

  const handleExportCsv = () => {
    if (!preview) return;
    const csv = buildPreviewCsv(preview.lines, {
      brandName: selectedBrandName,
      direction: preview.direction,
      amount: preview.amount,
    });
    downloadTextFile(
      `brand-bulk-pricing-${preview.brand_id}-${preview.manifest_sha256.slice(0, 8)}.csv`,
      csv,
      "text/csv;charset=utf-8",
    );
  };

  return (
    <div className="space-y-6 p-4 md:p-6" dir="rtl">
      <div>
        <h1 className="text-2xl font-bold">مدیریت گروهی قیمت‌ها</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          تنظیم گروهی <span className="font-mono text-xs">base_price</span> برای محصولات یک برند — فقط
          تغییر درصدی؛ قیمت پایه بدون تعریف یا ردیف دارای تعارض تغییر نمی‌کند.
        </p>
        <p className="text-amber-700 dark:text-amber-400 mt-2 text-sm">
          هشدار: پس از اعمال نهایی، بازگشت خودکار وجود ندارد. پیش از Apply حتماً پیش‌نمایش و تأیید را
          بررسی کنید.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>پیش‌نمایش و تأیید</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1 block text-sm">برند</label>
            <Select value={brandId} onValueChange={handleBrandChange}>
              <SelectTrigger>
                <SelectValue placeholder="انتخاب برند" />
              </SelectTrigger>
              <SelectContent>
                {brands.map((brand) => (
                  <SelectItem key={brand.id} value={String(brand.id)}>
                    {brand.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-sm">نوع تغییر</label>
            <Input value="درصد" disabled className="bg-muted" />
          </div>
          <div>
            <label className="mb-1 block text-sm">جهت</label>
            <Select value={direction} onValueChange={(v) => handleDirectionChange(v as BrandBulkAdjustmentDirection)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="increase">افزایش</SelectItem>
                <SelectItem value="decrease">کاهش</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-sm">درصد تغییر</label>
            <Input
              value={amount}
              onChange={(e) => handleAmountChange(e.target.value)}
              inputMode="decimal"
              dir="ltr"
              className="text-start tnum"
            />
            {!amountValidation.ok && amount.trim() !== "" ? (
              <p className="text-destructive mt-1 text-xs">{amountValidation.message}</p>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2 md:col-span-2 lg:col-span-4">
            <Button
              disabled={
                !brandId || previewMutation.isPending || !amountValidation.ok
              }
              onClick={() => previewMutation.mutate()}
            >
              {previewMutation.isPending ? "در حال پیش‌نمایش…" : "پیش‌نمایش"}
            </Button>
            <Button
              variant="secondary"
              disabled={!previewIsFresh || previewMutation.isPending || confirmMutation.isPending}
              onClick={() => confirmMutation.mutate()}
            >
              تأیید عملیات
            </Button>
            <Button
              variant="destructive"
              disabled={!activeConfirmedOperationId || !previewIsFresh || applyMutation.isPending}
              onClick={() => setStepUpOpen(true)}
            >
              اعمال نهایی (گام تأیید)
            </Button>
          </div>
          {preview && !previewIsFresh ? (
            <p className="text-amber-700 dark:text-amber-400 md:col-span-2 lg:col-span-4 text-sm">
              ورودی‌ها نسبت به پیش‌نمایش فعلی تغییر کرده‌اند — قبل از تأیید یا اعمال، دوباره پیش‌نمایش
              بگیرید.
            </p>
          ) : null}
        </CardContent>
      </Card>

      {preview ? (
        <>
          <Card>
            <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <CardTitle className="text-base sm:text-lg">
                خلاصه — {selectedBrandName}
              </CardTitle>
              <div className="text-muted-foreground flex flex-wrap gap-x-4 gap-y-1 text-xs sm:text-sm">
                <span>کل بررسی‌شده: {formatNumber(preview.total_products)}</span>
                <span>آماده اعمال: {formatNumber(preview.eligible_count)}</span>
                <span>تعارض: {formatNumber(preview.conflict_count)}</span>
                <span>رد شده: {formatNumber(preview.skipped_count)}</span>
                {typeof preview.inactive_count === "number" ? (
                  <span>غیرفعال: {formatNumber(preview.inactive_count)}</span>
                ) : null}
                {typeof preview.unavailable_count === "number" ? (
                  <span>ناموجود: {formatNumber(preview.unavailable_count)}</span>
                ) : null}
              </div>
            </CardHeader>
            {financialSummary && financialSummary.count > 0 ? (
              <CardContent className="grid gap-2 border-t pt-4 text-sm md:grid-cols-4">
                <p className="text-muted-foreground md:col-span-4 text-xs">
                  جمع‌ها فقط بر اساس قیمت پایه محصولات آماده اعمال هستند — نه فروش، ارزش موجودی یا درآمد.
                </p>
                <div>
                  <span className="text-muted-foreground">جمع قیمت پایه فعلی (قابل اعمال)</span>
                  <p className="font-medium">{formatToman(financialSummary.oldSum)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">جمع قیمت پیشنهادی</span>
                  <p className="font-medium">{formatToman(financialSummary.newSum)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">اختلاف کل</span>
                  <p className="font-medium">{formatToman(financialSummary.delta)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">تعداد محصولات قابل اعمال</span>
                  <p className="font-medium">{formatNumber(financialSummary.count)}</p>
                </div>
              </CardContent>
            ) : null}
          </Card>

          <Card>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <CardTitle className="text-base">
                جدول پیش‌نمایش ({formatNumber(filteredLines.length)} از {formatNumber(preview.lines.length)})
              </CardTitle>
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  value={lineFilter}
                  onValueChange={(v) => {
                    setLineFilter(v as PreviewFilter);
                    setPage(0);
                  }}
                >
                  <SelectTrigger className="w-[160px]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">همه</SelectItem>
                    <SelectItem value="pending">آماده اعمال</SelectItem>
                    <SelectItem value="conflict">تعارض</SelectItem>
                    <SelectItem value="skipped">رد شده</SelectItem>
                  </SelectContent>
                </Select>
                <Button type="button" variant="outline" size="sm" onClick={handleExportCsv}>
                  خروجی CSV
                </Button>
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-sm">
                <thead>
                  <tr className="border-b text-right">
                    <th className="p-2">شناسه</th>
                    <th className="p-2">SKU</th>
                    <th className="p-2">نام محصول</th>
                    <th className="p-2">قیمت فعلی</th>
                    <th className="p-2">قیمت جدید</th>
                    <th className="p-2">اختلاف</th>
                    <th className="p-2">درصد</th>
                    <th className="p-2">وضعیت</th>
                    <th className="p-2">دلیل تعارض</th>
                  </tr>
                </thead>
                <tbody>
                  {pageLines.map((line) => {
                    const diff =
                      line.old_base_price && line.new_base_price
                        ? moneyDiff(line.new_base_price, line.old_base_price)
                        : null;
                    return (
                      <tr key={line.product_id} className="border-muted/40 border-b">
                        <td className="p-2 font-mono text-xs">{toPersianDigits(line.product_id)}</td>
                        <td className="p-2 font-mono text-xs">{line.sku}</td>
                        <td className="p-2 max-w-[200px] truncate">{line.product_name ?? "—"}</td>
                        <td className="p-2 tnum">{line.old_base_price ? formatToman(line.old_base_price) : "—"}</td>
                        <td className="p-2 tnum">{line.new_base_price ? formatToman(line.new_base_price) : "—"}</td>
                        <td className="p-2 tnum">{diff ? formatToman(diff) : "—"}</td>
                        <td className="p-2 tnum">
                          {line.line_status === "pending"
                            ? `${toPersianDigits(preview.amount)}٪ (${preview.direction === "increase" ? "افزایش" : "کاهش"})`
                            : "—"}
                        </td>
                        <td className="p-2">{lineStatusFa[line.line_status] ?? line.line_status}</td>
                        <td className="p-2 text-xs">
                          {line.conflict_reason
                            ? (conflictReasonFa[line.conflict_reason] ?? line.conflict_reason)
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {filteredLines.length === 0 ? (
                <p className="text-muted-foreground py-4 text-center text-sm">ردیفی برای نمایش نیست.</p>
              ) : null}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                <span className="text-muted-foreground text-xs">
                  نمایش {toPersianDigits(safePage * PAGE_SIZE + 1)}–
                  {toPersianDigits(Math.min((safePage + 1) * PAGE_SIZE, filteredLines.length))} از{" "}
                  {toPersianDigits(filteredLines.length)}
                </span>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={safePage <= 0}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                  >
                    قبلی
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={safePage >= pageCount - 1}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    بعدی
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>تاریخچه عملیات</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {(historyQuery.data?.data ?? []).map((row) => (
            <div
              key={row.id}
              className="flex flex-wrap items-center justify-between gap-2 border-b py-2 text-sm"
            >
              <span>
                #{toPersianDigits(row.id)} — برند {toPersianDigits(row.brand_id)} — {row.status} —{" "}
                {row.direction === "increase" ? "افزایش" : "کاهش"} {toPersianDigits(row.amount)}٪
              </span>
              <span className="text-muted-foreground text-xs">
                تأیید: {new Date(row.confirmed_at).toLocaleString("fa-IR")}
                {row.applied_at ? ` · اعمال: ${new Date(row.applied_at).toLocaleString("fa-IR")}` : ""}
              </span>
            </div>
          ))}
          {!historyQuery.data?.data?.length ? (
            <p className="text-muted-foreground text-sm">هنوز عملیاتی ثبت نشده است.</p>
          ) : null}
        </CardContent>
      </Card>

      <StepUpDialog
        open={stepUpOpen}
        onOpenChange={setStepUpOpen}
        title="اعمال گروهی قیمت"
        description="برای اعمال تغییرات قیمت پایه، PIN مدیر را وارد کنید. در Production تا فعال‌شدن پرچم سرور، اعمال مسدود است."
        onVerified={(token) => {
          setStepUpOpen(false);
          applyMutation.mutate(token);
        }}
      />
    </div>
  );
}
