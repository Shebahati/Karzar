"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Search } from "react-iconly";

import { Input } from "@/components/ui/input";
import { catalogService } from "@/services/catalog";
import { ThemeToggle } from "@/components/theme-toggle";

const ROUTE_TITLES: { prefix: string; title: string }[] = [
  { prefix: "/catalog/products/new", title: "افزودن محصول جدید" },
  { prefix: "/catalog/products/deleted", title: "محصولات حذف‌شده" },
  { prefix: "/catalog/products", title: "مدیریت محصولات" },
  { prefix: "/catalog/categories", title: "دسته‌بندی‌ها" },
  { prefix: "/cms/nav-groups", title: "دسته‌بندی‌ها" },
  { prefix: "/cms/hero-design", title: "طراحی هیرو" },
  { prefix: "/cms/hero-slides", title: "طراحی هیرو" },
  { prefix: "/cms/home-layout", title: "مدیریت صفحه هوم" },
  { prefix: "/cms/static-pages", title: "مدیریت محتوای صفحات" },
  { prefix: "/cms/articles", title: "مقالات" },
  { prefix: "/cms/comments", title: "نظرات محصولات" },
  { prefix: "/cms/contacts", title: "پیام‌های تماس" },
  { prefix: "/orders", title: "سفارش‌ها" },
  { prefix: "/quotes", title: "استعلام‌های قیمت" },
  { prefix: "/finance/invoice-builder", title: "فاکتورساز" },
  { prefix: "/finance/issued-proformas", title: "پیش‌فاکتورهای صادر شده" },
  { prefix: "/customers", title: "مشتریان" },
  { prefix: "/audit-logs", title: "گزارش ممیزی" },
  { prefix: "/reports", title: "گزارش‌ها" },
  { prefix: "/documents", title: "اسناد" },
  { prefix: "/settings", title: "تنظیمات" },
];

function resolveTitle(pathname: string): string {
  if (pathname === "/") return "داشبورد";
  const match = ROUTE_TITLES.find((r) => pathname.startsWith(r.prefix));
  return match?.title ?? "کارزار";
}

export function Header() {
  const router = useRouter();
  const pathname = usePathname();
  const title = resolveTitle(pathname);
  const [sku, setSku] = useState("");
  const [matches, setMatches] = useState<
    Array<{ id: number; name: string; sku: string }>
  >([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [searchFailed, setSearchFailed] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const searchVersionRef = useRef(0);

  function openProduct(id: number) {
    searchVersionRef.current += 1;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSku("");
    setMatches([]);
    setIsOpen(false);
    setIsSearching(false);
    router.push(`/catalog/products/${id}/edit`);
  }

  async function lookupProducts(value: string, searchVersion: number) {
    try {
      const result = await catalogService.listProducts({ search: value, limit: 8 });
      if (searchVersion !== searchVersionRef.current) return;
      setMatches(result.data);
      setSearchFailed(false);
    } catch {
      if (searchVersion !== searchVersionRef.current) return;
      setMatches([]);
      setSearchFailed(true);
    } finally {
      if (searchVersion === searchVersionRef.current) setIsSearching(false);
    }
  }

  function handleSearchChange(value: string) {
    setSku(value);
    setMatches([]);
    setSearchFailed(false);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    const searchVersion = ++searchVersionRef.current;
    const term = value.trim();
    if (term.length < 2) {
      setIsOpen(false);
      setIsSearching(false);
      return;
    }
    setIsOpen(true);
    setIsSearching(true);
    debounceRef.current = setTimeout(
      () => void lookupProducts(term, searchVersion),
      350,
    );
  }

  useEffect(() => {
    return () => {
      searchVersionRef.current += 1;
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, []);

  return (
    <header className="glass sticky top-0 z-30 flex h-20 items-center gap-4 px-6 lg:px-8">
      <div className="flex min-w-0 flex-col">
        <h1 className="truncate text-xl font-bold text-ink">{title}</h1>
        <p className="text-xs text-muted-foreground">پنل مدیریت فروشگاه کارزار</p>
      </div>

      <ThemeToggle />
      <div
        className="relative ms-auto hidden w-72 md:block"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setIsOpen(false);
        }}
      >
        <span className="pointer-events-none absolute inset-y-0 start-3 flex items-center text-muted-foreground">
          <Search set="light" size={18} />
        </span>
        <Input
          aria-label="جستجوی محصولات"
          placeholder="جستجوی نام، کد یا برند..."
          className="bg-card/60 ps-10"
          dir="auto"
          value={sku}
          onFocus={() => {
            if (sku.trim().length >= 2) setIsOpen(true);
          }}
          onChange={(e) => handleSearchChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setIsOpen(false);
            if (e.key === "Enter" && isOpen && matches.length === 1) {
              e.preventDefault();
              openProduct(matches[0].id);
            }
          }}
        />
        {isOpen && (
          <div
            className="absolute inset-x-0 top-full z-50 mt-2 max-h-80 overflow-y-auto rounded-xl border border-border bg-card p-1 shadow-lg"
            dir="rtl"
          >
            {isSearching ? (
              <p className="px-3 py-3 text-sm text-muted-foreground">در حال جستجو...</p>
            ) : searchFailed ? (
              <p className="px-3 py-3 text-sm text-destructive">
                جستجو ناموفق بود. دوباره تلاش کنید.
              </p>
            ) : matches.length === 0 ? (
              <p className="px-3 py-3 text-sm text-muted-foreground">
                محصولی با این عبارت پیدا نشد.
              </p>
            ) : (
              <div role="listbox" aria-label="نتایج جستجوی محصولات">
                {matches.map((product) => (
                  <button
                    key={product.id}
                    type="button"
                    role="option"
                    aria-selected={false}
                    className="flex w-full flex-col gap-1 rounded-lg px-3 py-2 text-start text-sm hover:bg-accent focus:bg-accent focus:outline-none"
                    onClick={() => openProduct(product.id)}
                  >
                    <span className="w-full truncate font-medium">{product.name}</span>
                    <span className="w-full truncate text-xs text-muted-foreground" dir="ltr">
                      {product.sku}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="flex items-center gap-3 rounded-xl bg-card/60 py-1.5 pe-2 ps-3 shadow-soft">
        <div className="hidden flex-col items-end leading-tight sm:flex">
          <span className="text-sm font-bold text-foreground">مدیر سیستم</span>
          <span className="text-xs text-muted-foreground">سوپر ادمین</span>
        </div>
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">
          م
        </div>
      </div>
    </header>
  );
}
