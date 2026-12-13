"use client";

import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import {
  catalogProductEditor, TECHNICAL_KEYS,
  type CatalogContentPatch, type CatalogProductContent, type TechnicalKey, type TechnicalValue,
} from "@/services/catalog-product-editor";

const textFields = [
  { key: "name", label: "نام محصول", max: 255, multiline: false },
  { key: "short_description", label: "توضیحات کوتاه", max: 5000, multiline: true },
  { key: "description", label: "توضیحات", max: 50000, multiline: true },
  { key: "meta_title", label: "عنوان سئو", max: 255, multiline: false },
  { key: "meta_description", label: "توضیحات سئو", max: 500, multiline: true },
  { key: "warranty_text", label: "متن گارانتی", max: 255, multiline: false },
  { key: "pdf_catalog_url", label: "آدرس PDF کاتالوگ", max: 500, multiline: false },
] as const;
type TextKey = (typeof textFields)[number]["key"];
type TechnicalDraft = { type: "text" | "number" | "boolean"; value: string };

const labels: Record<TechnicalKey, string> = {
  range: "بازه اندازه‌گیری", accuracy: "دقت", resolution: "تفکیک‌پذیری",
  material: "جنس", standard: "استاندارد", battery_type: "نوع باتری",
  grade: "گرید", coating: "پوشش", geometry: "هندسه", insert_shape: "شکل اینسرت",
  corner_radius_mm: "شعاع گوشه (میلی‌متر)", diameter_mm: "قطر (میلی‌متر)",
  flutes: "تعداد پر", helix_angle: "زاویه مارپیچ", length_of_cut_mm: "طول برش (میلی‌متر)",
  point_angle: "زاویه نوک", flute_length_mm: "طول شیار (میلی‌متر)",
};
const fieldClass = "w-full rounded-lg border bg-background px-3 py-2 text-sm";

function asDraft(value: TechnicalValue | undefined): TechnicalDraft {
  if (typeof value === "number") return { type: "number", value: String(value) };
  if (typeof value === "boolean") return { type: "boolean", value: String(value) };
  return { type: "text", value: value ?? "" };
}

function parseTechnical(draft: TechnicalDraft): TechnicalValue {
  if (draft.type === "boolean") return draft.value === "true";
  if (draft.type === "number") {
    const parsed = Number(draft.value);
    if (!draft.value.trim() || !Number.isFinite(parsed)) throw new Error("Invalid numerical specification");
    return parsed;
  }
  return draft.value;
}

export function ProductContentForm({ product }: { product: CatalogProductContent }) {
  const client = useQueryClient();
  const [text, setText] = useState<Partial<Record<TextKey, string>>>({});
  const [technical, setTechnical] = useState<Partial<Record<TechnicalKey, TechnicalDraft>>>({});
  const [validation, setValidation] = useState("");
  const [notice, setNotice] = useState("");
  const busy = useRef(false);

  const mutation = useMutation({
    mutationFn: (patch: CatalogContentPatch) => catalogProductEditor.patch(product.id, patch),
    onSuccess: (saved) => {
      client.setQueryData(["catalog-workspace", "product", product.id], saved);
      setText({});
      setTechnical({});
      setNotice("تغییرات محتوا ذخیره شد.");
      void client.invalidateQueries({ queryKey: ["catalog-workspace", "products"] });
      void client.invalidateQueries({ queryKey: ["catalog-workspace", "statistics"] });
    },
    onError: () => setValidation("ذخیره تغییرات ناموفق بود. اطلاعات یا دسترسی را بررسی کنید."),
    onSettled: () => { busy.current = false; },
  });

  function changeTechnical(key: TechnicalKey, draft: TechnicalDraft) {
    setTechnical((previous) => ({ ...previous, [key]: draft }));
    setNotice("");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    setValidation("");
    setNotice("");
    const patch: CatalogContentPatch = {};
    try {
      for (const { key } of textFields) {
        const value = text[key];
        if (value === undefined || value === (product[key] ?? "")) continue;
        if (key === "name") {
          if (!value.trim()) throw new Error("Empty name");
          patch.name = value.trim();
        } else {
          patch[key] = value === "" ? null : value;
        }
      }
      const specs: Partial<Record<TechnicalKey, TechnicalValue>> = {};
      for (const key of TECHNICAL_KEYS) {
        const draft = technical[key];
        if (!draft) continue;
        const original = product.technical_specs[key];
        const initial = asDraft(original);
        if (draft.type === initial.type && draft.value === initial.value) continue;
        const value = parseTechnical(draft);
        if (original === undefined && value === "") continue;
        if (value !== original) specs[key] = value;
      }
      if (Object.keys(specs).length > 0) patch.technical_specs = specs;
      if (Object.keys(patch).length === 0) {
        setNotice("تغییری برای ذخیره وجود ندارد.");
        return;
      }
      busy.current = true;
      mutation.mutate(patch);
    } catch {
      setValidation("نام محصول و نوع مقادیر فنی را بررسی کنید.");
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5 rounded-xl border bg-card p-4 sm:p-6">
      <h2 className="text-xl font-bold">اطلاعات و مشخصات فنی</h2>
      <fieldset disabled={mutation.isPending} className="grid gap-4">
        {textFields.map(({ key, label, max, multiline }) => {
          const value = text[key] ?? product[key] ?? "";
          const change = (newValue: string) => {
            setText((previous) => ({ ...previous, [key]: newValue }));
            setNotice("");
          };
          return (
            <label key={key} className="grid gap-2 text-sm font-medium">
              <span id={"catalog-field-label-" + key}>{label}</span>
              {multiline ? (
                <textarea aria-labelledby={"catalog-field-label-" + key} className={fieldClass} value={value} maxLength={max} rows={key === "description" ? 6 : 3}
                  onChange={(event) => change(event.target.value)} />
              ) : (
                <input aria-labelledby={"catalog-field-label-" + key} className={fieldClass} value={value} maxLength={max} required={key === "name"}
                  dir={key === "pdf_catalog_url" ? "ltr" : "auto"}
                  onChange={(event) => change(event.target.value)} />
              )}
            </label>
          );
        })}
        <h3 className="border-t pt-4 font-bold">مشخصات فنی مجاز</h3>
        <div className="grid gap-4 md:grid-cols-2">
          {TECHNICAL_KEYS.map((key) => {
            const draft = technical[key] ?? asDraft(product.technical_specs[key]);
            return (
              <div key={key} className="space-y-2 rounded-lg border p-3">
                <label htmlFor={"spec-" + key} className="block text-sm font-medium">{labels[key]}</label>
                <div className="flex items-center gap-2">
                  {draft.type === "boolean" ? (
                    <select id={"spec-" + key} className={fieldClass} value={draft.value}
                      onChange={(event) => changeTechnical(key, { ...draft, value: event.target.value })}>
                      <option value="true">بله</option><option value="false">خیر</option>
                    </select>
                  ) : (
                    <input id={"spec-" + key} className={fieldClass} type={draft.type === "number" ? "number" : "text"}
                      step={draft.type === "number" ? "any" : undefined} value={draft.value} maxLength={2000}
                      onChange={(event) => changeTechnical(key, { ...draft, value: event.target.value })} />
                  )}
                  <select aria-label={"نوع " + labels[key]} className="rounded-lg border bg-background px-2 py-2 text-sm"
                    value={draft.type} onChange={(event) => {
                      const type = event.target.value as TechnicalDraft["type"];
                      changeTechnical(key, { type, value: type === "boolean" ? "false" : draft.value });
                    }}>
                    <option value="text">متن</option><option value="number">عدد</option><option value="boolean">بله/خیر</option>
                  </select>
                </div>
              </div>
            );
          })}
        </div>
      </fieldset>
      {validation && <p role="alert" className="text-sm text-destructive">{validation}</p>}
      {notice && <p role="status" className="text-sm">{notice}</p>}
      <button type="submit" disabled={mutation.isPending}
        className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-40">
        {mutation.isPending ? "در حال ذخیره…" : "ذخیره محتوا"}
      </button>
    </form>
  );
}
