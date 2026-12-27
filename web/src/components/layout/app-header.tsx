"use client";

import { ChevronDown, LogOut, Menu, User, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { translate as t } from "@/i18n/provider";
import { isActiveNav, type NavItem } from "./nav";

/** A top bar link: 8×14 padding, radius 8; the active one brand-soft with brand text. */
function linkClass(active: boolean): string {
  return `flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm transition-colors ${
    active ? "bg-brand-soft font-semibold text-brand" : "font-medium text-ink hover:bg-canvas"
  }`;
}

interface AppHeaderProps {
  items: NavItem[];
  pathname: string;
  displayName: string;
  roleNames: string;
  onLogout: () => void | Promise<void>;
}

/**
 * The white top bar (Deraah brand): the logo on the start side (right in RTL), the links the
 * user may open, «المزيد» for the rest, and the user with the sign-out button on the end side.
 * On small screens the links move into the ☰ menu.
 */
export function AppHeader({ items, pathname, displayName, roleNames, onLogout }: AppHeaderProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  // A user whose only links sit under «المزيد» (the robot PC's console) gets them in the bar.
  const flat = items.every((item) => item.more);
  const bar = flat ? items : items.filter((item) => !item.more);
  const more = flat ? [] : items.filter((item) => item.more);

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface">
      <div className="flex h-16 items-center gap-4 px-4 lg:px-8">
        <button
          type="button"
          className="rounded-md p-1.5 text-muted hover:bg-canvas xl:hidden"
          aria-label={t(mobileOpen ? "app.closeMenu" : "app.openMenu")}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((open) => !open)}
        >
          {mobileOpen ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
        <Link href={items[0]?.href ?? "/"} className="shrink-0">
          <Image src="/brand/deraah-logo.svg" alt={t("auth.logoAlt")} width={91} height={40} priority />
        </Link>
        <nav className="hidden min-w-0 items-center gap-1 xl:flex" aria-label={t("nav.label")}>
          {bar.map((item) => (
            <Link key={item.href} href={item.href} aria-current={isActiveNav(item, pathname) ? "page" : undefined} className={linkClass(isActiveNav(item, pathname))}>
              {t(item.labelKey)}
            </Link>
          ))}
          {more.length > 0 && <MoreMenu items={more} pathname={pathname} />}
        </nav>
        <UserBox displayName={displayName} roleNames={roleNames} onLogout={onLogout} />
      </div>
      {mobileOpen && (
        <nav className="border-t border-line p-3 xl:hidden">
          <ul className="space-y-1">
            {items.map((item) => (
              <li key={item.href}>
                <Link href={item.href} aria-current={isActiveNav(item, pathname) ? "page" : undefined} onClick={() => setMobileOpen(false)} className={linkClass(isActiveNav(item, pathname))}>
                  <item.icon className="size-5 shrink-0" aria-hidden />
                  {t(item.labelKey)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </header>
  );
}

/** «المزيد»: the pages outside the bar; closes on a choice, Escape or a click outside. */
function MoreMenu({ items, pathname }: { items: NavItem[]; pathname: string }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const active = items.some((item) => isActiveNav(item, pathname));

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)} className={linkClass(active)}>
        {t("nav.more")}
        <ChevronDown className="size-4" aria-hidden />
      </button>
      {open && (
        <ul className="absolute start-0 top-full z-40 mt-1 w-64 space-y-1 rounded-xl border border-line bg-surface p-2 shadow-lg">
          {items.map((item) => (
            <li key={item.href}>
              <Link href={item.href} aria-current={isActiveNav(item, pathname) ? "page" : undefined} onClick={() => setOpen(false)} className={linkClass(isActiveNav(item, pathname))}>
                <item.icon className="size-4 shrink-0" aria-hidden />
                {t(item.labelKey)}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function UserBox({ displayName, roleNames, onLogout }: Pick<AppHeaderProps, "displayName" | "roleNames" | "onLogout">) {
  return (
    <div className="ms-auto flex items-center gap-3">
      <span className="flex size-[34px] shrink-0 items-center justify-center rounded-full bg-brand text-white">
        <User className="size-4" aria-hidden />
      </span>
      <div className="hidden leading-tight sm:block">
        <div className="text-[13px] font-semibold text-ink">{displayName}</div>
        <div className="text-xs text-muted">{roleNames || t("auth.noRoles")}</div>
      </div>
      <button
        type="button"
        onClick={() => void onLogout()}
        title={t("auth.logout")}
        className="rounded-md p-1.5 text-muted hover:bg-canvas hover:text-ink"
      >
        <LogOut className="size-5" aria-hidden />
        <span className="sr-only">{t("auth.logout")}</span>
      </button>
    </div>
  );
}
