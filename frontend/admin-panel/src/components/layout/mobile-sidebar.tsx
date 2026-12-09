"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu } from "lucide-react";
import { Logout } from "react-iconly";

import { cn } from "@/lib/utils";
import { useLogout } from "@/hooks/use-logout";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { navSections } from "./nav.config";
import { LogoMark } from "./logo";

function matchesRoute(pathname: string, href: string, nested = false) {
  return pathname === href || (nested && href !== "/" && pathname.startsWith(href + "/"));
}

export function MobileSidebar() {
  const pathname = usePathname();
  const logout = useLogout();
  const [open, setOpen] = useState(false);
  const [previousPath, setPreviousPath] = useState(pathname);

  // Also close on history navigation or a programmatic route change.
  if (previousPath !== pathname) {
    setPreviousPath(pathname);
    setOpen(false);
  }

  useEffect(() => {
    // Match Tailwind's lg breakpoint; never keep a modal/scroll lock on desktop.
    const desktop = window.matchMedia("(min-width: 1024px)");
    const closeOnDesktop = () => {
      if (desktop.matches) setOpen(false);
    };
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  const close = () => setOpen(false);

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <button
          type="button"
          aria-label="باز کردن منوی مدیریت"
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
        >
          <Menu size={24} aria-hidden="true" />
        </button>
      </SheetTrigger>
      <SheetContent
        side="right"
        dir="rtl"
        aria-describedby={undefined}
        className="h-dvh w-[85vw] max-w-xs overflow-hidden bg-background"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-border/50 py-5 ps-4 pe-14">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-card shadow-soft">
            <LogoMark size={22} />
          </div>
          <div className="min-w-0">
            <SheetTitle>منوی مدیریت کارزار</SheetTitle>
            <p className="text-xs text-muted-foreground">پنل مدیریت</p>
          </div>
        </div>

        <nav aria-label="ناوبری مدیریت" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-3">
          {navSections.map((section) => (
            <div key={section.title} className="mb-3">
              <p className="px-3 pb-2 pt-2 text-xs font-bold text-muted-foreground">{section.title}</p>
              {section.items.map((item) => {
                const Icon = item.icon;
                const active = item.href
                  ? matchesRoute(pathname, item.href, item.matchPrefix)
                  : Boolean(item.children?.some((child) => matchesRoute(pathname, child.href, true)));
                const itemClass = cn(
                  "flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  active ? "bg-primary/10 font-bold text-primary" : "text-foreground hover:bg-muted",
                );

                if (item.children?.length) {
                  return (
                    <details key={item.label} open={active || undefined} className="mb-1">
                      <summary className={cn(itemClass, "cursor-pointer list-none")}>
                        <span className="shrink-0"><Icon set={active ? "bold" : "light"} size={22} /></span>
                        <span className="min-w-0 flex-1">{item.label}</span>
                        <span aria-hidden="true">⌄</span>
                      </summary>
                      {item.children.map((child) => (
                        <Link
                          key={child.href}
                          href={child.href}
                          onClick={close}
                          aria-current={pathname === child.href ? "page" : undefined}
                          className={cn("flex min-h-11 items-center rounded-lg py-2 ps-12 pe-3 text-sm hover:bg-muted", matchesRoute(pathname, child.href, true) && "font-bold text-primary")}
                        >
                          {child.label}
                        </Link>
                      ))}
                    </details>
                  );
                }
                if (!item.href) return null;
                return (
                  <Link key={item.label} href={item.href} onClick={close} className={itemClass} aria-current={pathname === item.href ? "page" : undefined}>
                    <span className="shrink-0"><Icon set={active ? "bold" : "light"} size={22} /></span>
                    <span className="min-w-0">{item.label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="shrink-0 border-t border-border/50 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <button
            type="button"
            onClick={() => { close(); void logout(); }}
            className="flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-bold text-muted-foreground hover:bg-muted hover:text-destructive"
          >
            <Logout set="light" size={20} />
            خروج
          </button>
        </div>
      </SheetContent>
    </Sheet>
  );
}
