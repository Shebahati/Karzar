"use client";

import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { env } from "@/config/env";
import { catalogProductEditor, IMAGE_ROLES, type ImageRole } from "@/services/catalog-product-editor";

const roleLabels: Record<ImageRole, string> = {
  legacy_unknown: "نامشخص",
  exact_model: "تصویر دقیق مدل",
  family_representative: "تصویر نماینده خانواده",
};
const buttonClass = "rounded-lg border px-3 py-2 text-sm disabled:opacity-40";

type Action =
  | { kind: "add"; url: string; role: ImageRole }
  | { kind: "upload"; file: File; role: ImageRole }
  | { kind: "primary" | "delete"; imageId: number }
  | { kind: "reorder"; ids: number[] };

function previewUrl(raw: string): string | null {
  try {
    const backend = new URL(env.BACKEND_MEDIA_ORIGIN);
    const url = raw.startsWith("/static/") ? new URL(raw, backend) : new URL(raw);
    if (url.username || url.password) return null;
    return url.protocol === "https:" || (url.protocol === "http:" && url.origin === backend.origin)
      ? url.href : null;
  } catch {
    return null;
  }
}

export function ProductImagesEditor({ productId }: { productId: number }) {
  const client = useQueryClient();
  const key = ["catalog-workspace", "images", productId] as const;
  const [url, setUrl] = useState("");
  const [role, setRole] = useState<ImageRole>("legacy_unknown");
  const [file, setFile] = useState<File | null>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const busy = useRef(false);

  const query = useQuery({
    queryKey: key,
    queryFn: () => catalogProductEditor.images(productId),
    retry: false,
  });
  const mutation = useMutation({
    mutationFn: (action: Action) => {
      switch (action.kind) {
        case "add": return catalogProductEditor.addImage(productId, action.url, action.role);
        case "upload": return catalogProductEditor.uploadImage(productId, action.file, action.role);
        case "primary": return catalogProductEditor.setPrimary(productId, action.imageId);
        case "delete": return catalogProductEditor.deleteImage(productId, action.imageId);
        case "reorder": return catalogProductEditor.reorderImages(productId, action.ids);
      }
    },
    onSuccess: (saved, action) => {
      client.setQueryData(key, saved);
      if (action.kind === "add") setUrl("");
      if (action.kind === "upload") {
        setFile(null);
        if (fileInput.current) fileInput.current.value = "";
      }
      setConfirmId(null);
      setMessage("تغییرات تصاویر ذخیره شد.");
      void client.invalidateQueries({ queryKey: ["catalog-workspace", "statistics"] });
    },
    onError: async () => {
      setError(true);
      setMessage("عملیات تصویر ناموفق بود. فهرست تصاویر دوباره بررسی می‌شود.");
      setConfirmId(null);
      await client.invalidateQueries({ queryKey: key });
    },
    onSettled: () => { busy.current = false; },
  });

  function execute(action: Action) {
    if (busy.current || query.isFetching || !query.data || query.isError) return;
    busy.current = true;
    setError(false);
    setMessage("");
    mutation.mutate(action);
  }

  const disabled = mutation.isPending || query.isFetching || query.isError || !query.data;
  const images = query.data?.images ?? [];

  function move(index: number, offset: number) {
    const target = index + offset;
    if (target < 0 || target >= images.length) return;
    const ids = images.map((image) => image.id);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    execute({ kind: "reorder", ids });
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    execute({ kind: "add", url, role });
  }

  return (
    <section className="space-y-5 rounded-xl border bg-card p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">تصاویر محصول</h2>
        <button type="button" className={buttonClass} disabled={query.isFetching || mutation.isPending}
          onClick={() => void query.refetch()}>به‌روزرسانی تصاویر</button>
      </div>
      {query.isError ? (
        <p role="alert">دریافت تصاویر ناموفق بود.</p>
      ) : query.isPending ? (
        <p role="status">در حال دریافت تصاویر…</p>
      ) : (
        <>
          {images.length === 0 && <p className="text-sm text-muted-foreground">تصویری ثبت نشده است.</p>}
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {images.map((image, index) => {
              const src = previewUrl(image.url);
              return (
                <li key={image.id} className="space-y-3 rounded-xl border p-3">
                  {src ? (
                    // External legacy image hosts are not enumerable for Next Image optimization.
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={src} alt={"تصویر " + (index + 1)} loading="lazy" referrerPolicy="no-referrer"
                      className="h-40 w-full rounded-md bg-muted object-contain" />
                  ) : <p className="flex h-40 items-center justify-center bg-muted text-sm">پیش‌نمایش در دسترس نیست</p>}
                  <p dir="ltr" className="break-all text-xs text-muted-foreground">{image.url}</p>
                  <p className="text-sm">{roleLabels[image.image_role]}{image.is_primary && " · تصویر اصلی"}</p>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={buttonClass} disabled={disabled || image.is_primary}
                      onClick={() => execute({ kind: "primary", imageId: image.id })}>تصویر اصلی</button>
                    <button type="button" className={buttonClass} disabled={disabled || index === 0}
                      onClick={() => move(index, -1)} aria-label={"تصویر " + (index + 1) + " جلوتر"}>جلوتر</button>
                    <button type="button" className={buttonClass} disabled={disabled || index === images.length - 1}
                      onClick={() => move(index, 1)} aria-label={"تصویر " + (index + 1) + " عقب‌تر"}>عقب‌تر</button>
                    <button type="button" className={buttonClass + " text-destructive"} disabled={disabled}
                      onClick={() => setConfirmId(image.id)}>حذف تصویر</button>
                  </div>
                  {confirmId === image.id && (
                    <div className="space-y-2 rounded-lg border p-3">
                      <p className="text-sm">این تصویر از محصول حذف شود؟</p>
                      <button type="button" className={buttonClass + " text-destructive"} disabled={disabled}
                        onClick={() => execute({ kind: "delete", imageId: image.id })}>تأیید حذف تصویر</button>
                      <button type="button" className={buttonClass} disabled={disabled}
                        onClick={() => setConfirmId(null)}>انصراف</button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <fieldset disabled={disabled} className="space-y-4 border-t pt-4">
            <label className="grid gap-2 text-sm font-medium">
              نوع تصویر جدید
              <select value={role} onChange={(event) => setRole(event.target.value as ImageRole)}
                className="rounded-lg border bg-background px-3 py-2">
                {IMAGE_ROLES.map((value) => <option key={value} value={value}>{roleLabels[value]}</option>)}
              </select>
            </label>
            <form onSubmit={add} className="flex flex-wrap items-end gap-2">
              <label className="grid min-w-0 flex-1 gap-2 text-sm font-medium">
                URL تصویر
                <input dir="ltr" type="url" required maxLength={500} value={url}
                  onChange={(event) => setUrl(event.target.value)}
                  className="w-full rounded-lg border bg-background px-3 py-2" />
              </label>
              <button type="submit" className={buttonClass} disabled={!url.trim()}>افزودن از لینک</button>
            </form>
            <form onSubmit={(event) => { event.preventDefault(); if (file) execute({ kind: "upload", file, role }); }}
              className="flex flex-wrap items-end gap-2">
              <label className="grid min-w-0 flex-1 gap-2 text-sm font-medium">
                فایل تصویر
                <input ref={fileInput} type="file" accept="image/*"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                  className="w-full rounded-lg border bg-background px-3 py-2" />
              </label>
              <button type="submit" className={buttonClass} disabled={!file}>بارگذاری تصویر</button>
            </form>
          </fieldset>
        </>
      )}
      {mutation.isPending && <p role="status">در حال انجام عملیات تصویر…</p>}
      {message && <p role={error ? "alert" : "status"} className={error ? "text-sm text-destructive" : "text-sm"}>{message}</p>}
    </section>
  );
}
