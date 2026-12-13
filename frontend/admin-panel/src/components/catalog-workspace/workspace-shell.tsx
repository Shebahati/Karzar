"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/theme-toggle";
import { useLogout } from "@/hooks/use-logout";

const navigation = [
  { href: "/catalog-workspace", label: "داشبورد کاتالوگ" },
  { href: "/catalog-workspace/products", label: "محصولات" },
  { href: "/catalog-workspace/articles", label: "پیش‌نویس مقالات" },
] as const;

/** Deliberately separate from the super-admin sidebar and global SKU search. */
export function CatalogWorkspaceShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const logout = useLogout();

  return (
    <div className="min-h-screen bg-background text-foreground" dir="rtl">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-8">
          <div>
            <p className="text-xl font-bold text-foreground">کارزار | مدیریت کاتالوگ</p>
            <p className="mt-1 text-xs text-muted-foreground">
              پیش‌نمایش برای مدیر اصلی
            </p>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <button
              type="button"
              onClick={logout}
              className="rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted"
            >
              خروج
            </button>
          </div>
        </div>
        <nav aria-label="منوی مدیریت کاتالوگ" className="mx-auto flex max-w-7xl flex-wrap gap-2 px-4 pb-3 sm:px-8">
          {navigation.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={active
                  ? "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
                  : "rounded-lg px-4 py-2 text-sm font-medium text-muted-foreground hover:bg-muted"}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-8 sm:py-8">{children}</main>
    </div>
  );
}
