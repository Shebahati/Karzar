"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useProductsByIds } from "@/features/catalog/queries";
import { catalogService } from "@/services/catalog";
import { isEligibleHomeCuratedProduct } from "./home-curated-product-eligibility";

export function HomeCuratedCarouselEditor({
  productIds,
  displayLimit,
  onChange,
}: {
  productIds: number[];
  displayLimit: number;
  onChange: (ids: number[]) => void;
}) {
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);

  const selected = useProductsByIds(productIds);
  const selectedById = new Map((selected.data ?? []).map((p) => [p.id, p]));
  const matched = useQuery({
    queryKey: ["home-layout", "curated-search", debouncedSearch],
    queryFn: () => catalogService.listProducts({
      search: debouncedSearch,
      limit: 30,
      is_active: true,
      in_stock: true,
    }),
    enabled: debouncedSearch.length >= 2,
    retry: false,
    staleTime: 10_000,
  });
  const move = (index: number, offset: -1 | 1) => {
    const next = index + offset;
    if (next < 0 || next >= productIds.length) return;
    const copy = [...productIds];
    [copy[index], copy[next]] = [copy[next]!, copy[index]!];
    onChange(copy);
  };

  return (
    <div className="space-y-3 rounded-lg border border-border/60 p-3">
      <p className="text-sm font-semibold">چینش دستی محصولات کروسل</p>
      <p className="text-xs leading-relaxed text-muted-foreground">
        از ۱ تا ۴۸ محصول با SKU یا نام جست‌وجو و به ترتیب دلخواه انتخاب کنید.
        این حالت می‌تواند محصولات چند دسته را کنار هم قرار دهد؛ فقط محصولات فعال،
        موجود و دارای قیمت و عکس غیرپیش‌فرض برای انتشار پذیرفته می‌شوند.
        هنگام نمایش نیز فروشگاه اعتبار عکس و موجودی را دوباره کنترل می‌کند.
      </p>
      <p className="text-xs">انتخاب‌شده: {productIds.length.toLocaleString("fa-IR")} از ۴۸
        {" · "} ظرفیت نمایشی: {displayLimit.toLocaleString("fa-IR")}
      </p>
      <Input
        aria-label="جست‌وجوی محصولات کروسل"
        placeholder="جست‌وجو با نام یا SKU (حداقل دو نویسه)"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {debouncedSearch.length >= 2 && matched.isFetching ? (
        <p role="status" className="text-xs">در حال جست‌وجو…</p>
      ) : null}
      {debouncedSearch.length >= 2 && matched.isError ? (
        <p role="alert" className="text-xs text-destructive">جست‌وجو ناموفق بود؛ دوباره امتحان کنید.</p>
      ) : null}
      {debouncedSearch.length >= 2 && matched.data && (
        <div aria-label="نتایج جست‌وجوی کروسل" className="max-h-52 space-y-1 overflow-y-auto rounded border p-2">
          {matched.data.data.map((product) => {
            const valid = isEligibleHomeCuratedProduct(product);
            return (
              <div key={product.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-1 text-xs">
                <span className="min-w-0 flex-1">{product.name} · {product.sku}</span>
                <Button type="button" size="sm" variant="outline"
                  disabled={!valid || productIds.includes(product.id) || productIds.length >= 48}
                  onClick={() => {
                    onChange([...productIds, product.id]);
                    setSearch("");
                    setDebouncedSearch("");
                  }}
                >{valid ? "افزودن" : "فاقد شرایط"}</Button>
              </div>
            );
          })}
          {matched.data.data.length === 0 && <p className="text-xs">محصولی یافت نشد.</p>}
        </div>
      )}
      {selected.isError && (
        <p role="alert" className="text-xs text-destructive">
          دریافت جزئیات محصولات انتخاب‌شده ناموفق بود؛ انتشار نباید انجام شود.
        </p>
      )}
      <div className="space-y-2">
        {productIds.map((id, index) => {
          const product = selectedById.get(id);
          const valid = product && isEligibleHomeCuratedProduct(product);
          return (
            <div key={id} className="flex flex-wrap items-center gap-2 rounded border p-2 text-xs">
              <span className="w-7 text-muted-foreground">{index + 1}.</span>
              <span className="min-w-0 flex-1">
                {product ? `${product.name} · ${product.sku}` : `شناسهٔ ${id}`}
              </span>
              {!valid && !selected.isLoading && (
                <span className="text-destructive">فاقد شرایط یا حذف‌شده</span>
              )}
              <Button type="button" variant="outline" size="sm" disabled={index === 0}
                onClick={() => move(index, -1)}>بالا</Button>
              <Button type="button" variant="outline" size="sm" disabled={index === productIds.length - 1}
                onClick={() => move(index, 1)}>پایین</Button>
              <Button type="button" variant="outline" size="sm"
                onClick={() => onChange(productIds.filter((x) => x !== id))}>حذف</Button>
            </div>
          );
        })}
      </div>
      {productIds.length === 0 && (
        <p className="text-xs text-muted-foreground">
          هنوز محصولی انتخاب نشده است. برای انتشار در حالت دستی دست‌کم یک کالا لازم است.
        </p>
      )}
    </div>
  );
}
