"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";

import { env } from "@/config/env";
import { CATALOG_PAGE_SIZE, catalogWorkspaceService } from "@/services/catalog-workspace";

export default function CatalogWorkspaceProducts() {
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [skip, setSkip] = useState(0);
  const query = useQuery({
    queryKey: ["catalog-workspace", "products", skip, search],
    queryFn: () => catalogWorkspaceService.products(skip, search),
    enabled: !env.USE_MOCK,
    retry: false,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSkip(0);
    setSearch(input.trim());
  }

  return (
    <section className="space-y-5">
      <h1 className="text-2xl font-bold">محصولات</h1>
      {env.USE_MOCK ? (
        <p role="status" className="rounded-xl border bg-card p-5">فهرست کاتالوگ در حالت آزمایشی در دسترس نیست.</p>
      ) : (
        <>
          <form onSubmit={submit} className="flex flex-wrap items-end gap-3 rounded-xl border bg-card p-4">
            <label className="flex min-w-0 flex-1 flex-col gap-2 text-sm font-medium" htmlFor="catalog-search">
              جستجوی نام یا SKU
              <input id="catalog-search" value={input} onChange={(event) => setInput(event.target.value)}
                maxLength={255} className="w-full rounded-lg border bg-background px-3 py-2" />
            </label>
            <button type="submit" className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
              جستجو
            </button>
            {search && (
              <button type="button" onClick={() => { setInput(""); setSearch(""); setSkip(0); }}
                className="rounded-lg border px-4 py-2 text-sm">پاک کردن</button>
            )}
          </form>
          {query.isError ? (
            <div role="alert" className="rounded-xl border bg-card p-5">
              <p>دریافت محصولات ناموفق بود.</p>
              <button type="button" onClick={() => void query.refetch()} className="mt-3 rounded-lg border px-4 py-2 text-sm">
                تلاش مجدد
              </button>
            </div>
          ) : query.isPending ? (
            <p role="status" className="rounded-xl border bg-card p-5">در حال دریافت محصولات…</p>
          ) : (
            <div className="overflow-hidden rounded-xl border bg-card">
              {query.data.items.length === 0 ? (
                <p className="p-5">محصولی یافت نشد.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-sm">
                    <thead className="border-b bg-muted/50 text-muted-foreground">
                      <tr>
                        <th scope="col" className="p-4 font-medium">نام محصول</th>
                        <th scope="col" className="p-4 font-medium">SKU</th>
                        <th scope="col" className="p-4 font-medium">وضعیت کاتالوگ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {query.data.items.map((row) => (
                        <tr key={row.id}>
                          <td className="min-w-48 p-4 font-medium">
                            <Link className="text-primary hover:underline" href={"/catalog-workspace/products/" + row.id}>
                              {row.name}
                            </Link>
                          </td>
                          <td className="p-4" dir="ltr">{row.sku}</td>
                          <td className="p-4">{row.is_active ? "فعال" : "غیرفعال"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="flex flex-wrap items-center justify-between gap-3 border-t p-4">
                <p className="text-sm text-muted-foreground">
                  تعداد نتایج: {query.data.total.toLocaleString("fa-IR")}
                </p>
                <div className="flex gap-2">
                  <button type="button" disabled={skip === 0 || query.isFetching}
                    onClick={() => setSkip(Math.max(0, skip - CATALOG_PAGE_SIZE))}
                    className="rounded-lg border px-3 py-2 text-sm disabled:opacity-40">قبلی</button>
                  <button type="button" disabled={skip + CATALOG_PAGE_SIZE >= query.data.total || query.isFetching}
                    onClick={() => setSkip(skip + CATALOG_PAGE_SIZE)}
                    className="rounded-lg border px-3 py-2 text-sm disabled:opacity-40">بعدی</button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
