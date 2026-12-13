"use client";

import { useRef, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";

import { catalogArticles, type ArticleBlock, type ArticleDraft, type ArticlePatch } from "@/services/catalog-articles";

const fieldClass = "w-full rounded-lg border bg-background px-3 py-2 text-sm";
const buttonClass = "rounded-lg border px-3 py-2 text-sm disabled:opacity-40";
const blockLabels = { paragraph: "پاراگراف", heading: "عنوان", list: "فهرست" };

export function ArticleDraftForm({ initial, onSaved }: {
  initial: ArticleDraft | null;
  onSaved: (draft: ArticleDraft) => void;
}) {
  const [baseline, setBaseline] = useState(initial);
  const [slug, setSlug] = useState(initial?.slug ?? "");
  const [title, setTitle] = useState(initial?.title ?? "");
  const [excerpt, setExcerpt] = useState(initial?.excerpt ?? "");
  const [minutes, setMinutes] = useState(String(initial?.reading_minutes ?? 5));
  const [blocks, setBlocks] = useState<ArticleBlock[]>(initial?.blocks ?? []);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const busy = useRef(false);
  const editable = baseline === null || baseline.blocks_editable;

  const mutation = useMutation({
    mutationFn: (payload: ArticlePatch & { slug?: string }) => {
      if (baseline) return catalogArticles.patch(baseline.id, payload);
      return catalogArticles.create({
        slug: payload.slug ?? "", title: payload.title ?? "", excerpt: payload.excerpt ?? "",
        reading_minutes: payload.reading_minutes ?? 5, blocks: payload.blocks ?? [],
      });
    },
    onSuccess: (saved) => {
      setBaseline(saved);
      setSlug(saved.slug);
      setTitle(saved.title);
      setExcerpt(saved.excerpt);
      setMinutes(String(saved.reading_minutes));
      setBlocks(saved.blocks ?? []);
      setMessage("پیش‌نویس ذخیره شد.");
      onSaved(saved);
    },
    onError: () => {
      setFailed(true);
      setMessage("ذخیره پیش‌نویس ناموفق بود. اطلاعات یا دسترسی را بررسی کنید.");
    },
    onSettled: () => { busy.current = false; },
  });

  function changeBlock(index: number, next: ArticleBlock) {
    setBlocks((current) => current.map((block, i) => i === index ? next : block));
  }

  function move(index: number, offset: number) {
    setBlocks((current) => {
      const target = index + offset;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    setFailed(false);
    setMessage("");
    const number = Number(minutes);
    const patch: ArticlePatch & { slug?: string } = {};
    if (!baseline) patch.slug = slug.trim();
    if (!baseline || title !== baseline.title) patch.title = title.trim();
    if (!baseline || excerpt !== baseline.excerpt) patch.excerpt = excerpt.trim();
    if (!baseline || number !== baseline.reading_minutes) patch.reading_minutes = number;
    if (editable && (!baseline || JSON.stringify(blocks) !== JSON.stringify(baseline.blocks))) patch.blocks = blocks;
    if (Object.keys(patch).length === 0) {
      setMessage("تغییری برای ذخیره وجود ندارد.");
      return;
    }
    busy.current = true;
    mutation.mutate(patch);
  }

  return (
    <form onSubmit={submit} className="space-y-5 rounded-xl border bg-card p-4 sm:p-6">
      <h2 className="text-xl font-bold">{baseline ? "ویرایش پیش‌نویس" : "ایجاد پیش‌نویس"}</h2>
      <fieldset disabled={mutation.isPending} className="grid gap-4">
        <label className="grid gap-2 text-sm font-medium">
          نامک مقاله
          <input className={fieldClass} dir="ltr" value={slug} onChange={(event) => setSlug(event.target.value)}
            required maxLength={200} readOnly={baseline !== null} />
        </label>
        <label className="grid gap-2 text-sm font-medium">
          عنوان مقاله
          <input className={fieldClass} value={title} onChange={(event) => setTitle(event.target.value)} required maxLength={255} />
        </label>
        <label className="grid gap-2 text-sm font-medium">
          خلاصه مقاله
          <textarea className={fieldClass} value={excerpt} onChange={(event) => setExcerpt(event.target.value)} required maxLength={10000} rows={4} />
        </label>
        <label className="grid gap-2 text-sm font-medium">
          زمان مطالعه (دقیقه)
          <input className={fieldClass} type="number" min={1} max={180} step={1} value={minutes}
            onChange={(event) => setMinutes(event.target.value)} required />
        </label>
        <h3 className="border-t pt-4 font-bold">متن مقاله</h3>
        {!editable ? (
          <p role="status" className="rounded-lg border p-3 text-sm">ساختار قدیمی متن باید توسط مدیر اصلی بررسی شود؛ متن موجود تغییر نمی‌کند.</p>
        ) : (
          <>
            {blocks.map((block, index) => (
              <div key={index} className="space-y-3 rounded-lg border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium">{blockLabels[block.type]} {index + 1}</p>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={buttonClass} disabled={index === 0}
                      onClick={() => move(index, -1)} aria-label={"بخش " + (index + 1) + " بالاتر"}>بالاتر</button>
                    <button type="button" className={buttonClass} disabled={index === blocks.length - 1}
                      onClick={() => move(index, 1)} aria-label={"بخش " + (index + 1) + " پایین‌تر"}>پایین‌تر</button>
                    <button type="button" className={buttonClass} onClick={() => setBlocks((current) => current.filter((_, i) => i !== index))}
                      aria-label={"حذف بخش " + (index + 1)}>حذف بخش متن</button>
                  </div>
                </div>
                {block.type === "list" ? (
                  <div className="space-y-2">
                    {block.items.map((item, itemIndex) => (
                      <div key={itemIndex} className="flex gap-2">
                        <input className={fieldClass} aria-label={"مورد " + (itemIndex + 1) + " بخش " + (index + 1)}
                          required maxLength={2000} value={item} onChange={(event) => changeBlock(index, {
                            type: "list", items: block.items.map((value, i) => i === itemIndex ? event.target.value : value),
                          })} />
                        <button type="button" className={buttonClass} disabled={block.items.length === 1}
                          onClick={() => changeBlock(index, { type: "list", items: block.items.filter((_, i) => i !== itemIndex) })}>حذف مورد</button>
                      </div>
                    ))}
                    <button type="button" className={buttonClass} disabled={block.items.length >= 100}
                      onClick={() => changeBlock(index, { type: "list", items: [...block.items, ""] })}>افزودن مورد</button>
                  </div>
                ) : (
                  <textarea className={fieldClass} rows={block.type === "heading" ? 2 : 5}
                    aria-label={"متن بخش " + (index + 1)} required maxLength={20000} value={block.text}
                    onChange={(event) => changeBlock(index, { type: block.type, text: event.target.value })} />
                )}
              </div>
            ))}
            <div className="flex flex-wrap gap-2">
              <button type="button" className={buttonClass} disabled={blocks.length >= 200}
                onClick={() => setBlocks((current) => [...current, { type: "paragraph", text: "" }])}>افزودن پاراگراف</button>
              <button type="button" className={buttonClass} disabled={blocks.length >= 200}
                onClick={() => setBlocks((current) => [...current, { type: "heading", text: "" }])}>افزودن عنوان</button>
              <button type="button" className={buttonClass} disabled={blocks.length >= 200}
                onClick={() => setBlocks((current) => [...current, { type: "list", items: [""] }])}>افزودن فهرست</button>
            </div>
          </>
        )}
      </fieldset>
      {message && <p role={failed ? "alert" : "status"} className={failed ? "text-sm text-destructive" : "text-sm"}>{message}</p>}
      <button type="submit" disabled={mutation.isPending}
        className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-40">
        {mutation.isPending ? "در حال ذخیره…" : "ذخیره پیش‌نویس"}
      </button>
    </form>
  );
}
