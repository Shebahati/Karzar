"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";

import { env } from "@/config/env";
import { ProductContentForm } from "@/components/catalog-workspace/product-content-form";
import { ProductImagesEditor } from "@/components/catalog-workspace/product-images-editor";
import { catalogProductEditor } from "@/services/catalog-product-editor";

export default function CatalogWorkspaceProductPage() {
  const params = useParams<{ id: string }>();
  const rawId = params.id;
  const id = typeof rawId === "string" && /^[1-9][0-9]*$/.test(rawId) ? Number(rawId) : NaN;
  const valid = Number.isSafeInteger(id) && id > 0;
  const query = useQuery({
    queryKey: ["catalog-workspace", "product", id],
    queryFn: () => catalogProductEditor.read(id),
    enabled: valid && !env.USE_MOCK,
    retry: false,
  });

  return (
    <section className="space-y-5">
      <Link href="/catalog-workspace/products" className="inline-block text-sm font-medium text-primary">
        بازگشت به محصولات
      </Link>
      {!valid ? (
        <p role="alert">شناسه محصول معتبر نیست.</p>
      ) : env.USE_MOCK ? (
        <p role="status">ویرایش کاتالوگ در حالت آزمایشی در دسترس نیست.</p>
      ) : query.isError ? (
        <div role="alert">
          <p>دریافت محصول ناموفق بود.</p>
          <button type="button" onClick={() => void query.refetch()} className="mt-3 rounded-lg border px-4 py-2">تلاش مجدد</button>
        </div>
      ) : query.isPending ? (
        <p role="status">در حال دریافت محصول…</p>
      ) : (
        <>
          <div className="space-y-2">
            <h1 className="text-2xl font-bold">{query.data.name}</h1>
            <p className="text-sm text-muted-foreground">SKU: <span dir="ltr">{query.data.sku}</span></p>
          </div>
          <ProductContentForm key={"content-" + id} product={query.data} />
          <ProductImagesEditor key={"images-" + id} productId={id} />
        </>
      )}
    </section>
  );
}
