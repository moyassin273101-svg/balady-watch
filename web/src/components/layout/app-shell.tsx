"use client";

import { Menu, User, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { translate as t } from "@/i18n/provider";
import { CURRENT_USER } from "@/mocks/data";
import { NAV_ITEMS } from "./nav";

/**
 * App frame: sidebar on the start side (right in RTL) and a top header.
 * Uses the i18n `translate` directly so it renders outside the Refine context.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <div className="flex min-h-dvh">
      {open && (
        <button
          type="button"
          aria-label={t("app.closeMenu")}
          className="fixed inset-0 z-30 bg-black/30 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 start-0 z-40 flex w-64 flex-col border-e border-line bg-surface transition-transform lg:static ${
          open ? "" : "max-lg:translate-x-full max-lg:ltr:-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between gap-2 border-b border-line px-5">
          <Link href="/tasks" className="flex flex-col leading-tight" onClick={() => setOpen(false)}>
            <span className="text-lg font-bold text-brand">{t("app.name")}</span>
            <span className="text-xs text-muted">{t("app.tagline")}</span>
          </Link>
          <button
            type="button"
            className="rounded-md p-1 text-muted hover:bg-canvas lg:hidden"
            aria-label={t("app.closeMenu")}
            onClick={() => setOpen(false)}
          >
            <X className="size-5" />
          </button>
        </div>
        <nav className="flex-1 overflow-y-auto p-3">
          <ul className="space-y-1">
            {NAV_ITEMS.map(({ href, labelKey, icon: Icon }) => {
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setOpen(false)}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                      active ? "bg-brand-soft text-brand" : "text-ink hover:bg-canvas"
                    }`}
                  >
                    <Icon className="size-5 shrink-0" aria-hidden />
                    {t(labelKey)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur lg:px-8">
          <button
            type="button"
            className="rounded-md p-1.5 text-muted hover:bg-canvas lg:hidden"
            aria-label={t("app.openMenu")}
            onClick={() => setOpen(true)}
          >
            <Menu className="size-5" />
          </button>
          <span className="rounded-full bg-warning-soft px-3 py-1 text-xs font-medium text-warning-ink">
            {t("app.mockNotice")}
          </span>
          <div className="ms-auto flex items-center gap-3">
            <div className="text-end leading-tight">
              <div className="text-sm font-semibold">{CURRENT_USER.name}</div>
              <div className="text-xs text-muted">
                {CURRENT_USER.roles.map((r) => t(`roles.${r}`)).join(" · ")}
              </div>
            </div>
            <span className="flex size-9 items-center justify-center rounded-full bg-brand-soft text-brand">
              <User className="size-5" aria-hidden />
            </span>
          </div>
        </header>
        <main className="flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
