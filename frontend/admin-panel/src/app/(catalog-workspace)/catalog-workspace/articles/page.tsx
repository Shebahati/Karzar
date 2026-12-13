"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { env } from "@/config/env";
import { ArticleDraftForm } from "@/components/catalog-workspace/article-draft-form";
import { ARTICLE_PAGE_SIZE, catalogArticles, type ArticleDraft } from "@/services/catalog-articles";

const button = "rounded-lg border px-4 py-2 text-sm disabled:opacity-40";
const primary = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground";

export default function ArticlesPage() {
  const [mode, setMode] = useState<"list" | "new" | number>("list");
  const [skip, setSkip] = useState(0);
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["catalog-workspace", "articles", skip],
    queryFn: () => catalogArticles.list(skip),
    enabled: !env.USE_MOCK && mode === "list",
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["catalog-workspace", "article", mode],
    queryFn: () => catalogArticles.read(typeof mode === "number" ? mode : 0),
    enabled: !env.USE_MOCK && typeof mode === "number",
    retry: false,
  });

  function saved(draft: ArticleDraft) {
    client.setQueryData(["catalog-workspace", "article", draft.id], draft);
    void client.invalidateQueries({ queryKey: ["catalog-workspace", "articles"] });
  }

  if (env.USE_MOCK) return <p role="alert">ویرایش پیش‌نویس در حالت آزمایشی در دسترس نیست.</p>;

  if (mode !== "list") return (
    <section className="space-y-4">
      <button type="button" className={button} onClick={() => setMode("list")}>بازگشت به فهرست</button>
      {mode === "new" ? <ArticleDraftForm key="new" initial={null} onSaved={saved} /> :
        detail.isPending ? <p role="status">در حال بارگیری…</p> :
        detail.isError ? <div role="alert">دریافت پیش‌نویس ناموفق بود. <button className={button} onClick={() => void detail.refetch()}>تلاش مجدد</button></div> :
        <ArticleDraftForm key={mode} initial={detail.data} onSaved={saved} />}
    </section>
  );

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">پیش‌نویس مقالات</h1>
        <button type="button" className={primary} onClick={() => setMode("new")}>پیش‌نویس جدید</button>
      </div>
      {list.isPending ? <p role="status">در حال بارگیری…</p> : list.isError ?
        <div role="alert">دریافت فهرست ناموفق بود. <button className={button} onClick={() => void list.refetch()}>تلاش مجدد</button></div> : (
        <>
          <div className="rounded-xl border bg-card">
            {list.data.items.length === 0 ? <p className="p-4">پیش‌نویسی یافت نشد.</p> :
              <ul className="divide-y">
                {list.data.items.map((draft) => (
                  <li key={draft.id} className="flex flex-wrap items-center justify-between gap-2 p-4">
                    <button className="text-start font-semibold text-primary hover:underline" onClick={() => setMode(draft.id)}>{draft.title}</button>
                    <span dir="ltr" className="break-all text-sm text-muted-foreground">{draft.slug}</span>
                  </li>
                ))}
              </ul>}
          </div>
          <div className="flex items-center justify-between gap-2">
            <button type="button" className={button} disabled={skip === 0} onClick={() => setSkip(Math.max(0, skip - ARTICLE_PAGE_SIZE))}>قبلی</button>
            <span className="text-sm text-muted-foreground">{list.data.total.toLocaleString("fa-IR")} پیش‌نویس</span>
            <button type="button" className={button} disabled={skip + ARTICLE_PAGE_SIZE >= list.data.total} onClick={() => setSkip(skip + ARTICLE_PAGE_SIZE)}>بعدی</button>
          </div>
        </>
      )}
    </section>
  );
}
