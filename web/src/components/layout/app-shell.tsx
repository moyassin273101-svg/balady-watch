"use client";

import { LogOut, Menu, User, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { NoPermissionState } from "@/components/ui/no-permission-state";
import { canOpenPage } from "@/lib/page-permissions";
import { useAuth } from "@/providers/auth-provider";
import { translate as t } from "@/i18n/provider";
import { visibleNavItems } from "./nav";
import type { MeOut } from "@/types";

/**
 * App frame: sidebar on the start side (right in RTL) and a top header.
 * Uses the i18n `translate` directly so it renders outside the Refine context.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const { status, user, error, login, logout } = useAuth();

  // The OIDC callback pages must render without the sidebar and without the sign-in gate.
  if (pathname.startsWith("/auth")) return <>{children}</>;
  if (status === "loading") return <LoadingScreen />;
  if (status === "unauthenticated" || !user) return <SignInScreen error={error} onLogin={login} />;

  const displayName = user.display_name ?? user.email;
  const roleNames = [...new Set(user.roles.map((grant) => grant.role))]
    .map((role) => t(`roles.${role}`, role))
    .join(" · ");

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
      <AppSidebar open={open} onClose={() => setOpen(false)} user={user} pathname={pathname} />
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader
          openMenu={() => setOpen(true)}
          displayName={displayName}
          roleNames={roleNames}
          onLogout={logout}
        />
        {/* A page the user may not open is never rendered, so it makes no API call. */}
        <main className="flex-1 p-4 lg:p-8">
          {canOpenPage(user.permissions, pathname) ? children : <NoPermissionState />}
        </main>
      </div>
    </div>
  );
}

function LoadingScreen() {
  return (
    <div className="flex min-h-dvh items-center justify-center p-8">
      <p className="text-muted">{t("app.loading")}</p>
    </div>
  );
}

function SignInScreen({ error, onLogin }: { error: string | null; onLogin: () => void | Promise<void> }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas p-6">
      <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-8 text-center shadow-sm">
        <p className="text-sm font-medium text-muted">{t("app.tagline")}</p>
        <h1 className="mt-1 text-2xl font-bold text-brand">{t("app.name")}</h1>
        <p className="mt-4 text-sm text-ink">{t("auth.subtitle")}</p>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
            {error}
          </p>
        )}
        <button
          type="button"
          onClick={() => void onLogin()}
          className="mt-6 w-full rounded-lg bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:opacity-90"
        >
          {t("auth.login")}
        </button>
        <p className="mt-4 text-xs text-muted">{t("auth.provider")}</p>
      </div>
    </div>
  );
}

interface AppSidebarProps {
  open: boolean;
  onClose: () => void;
  user: MeOut;
  pathname: string;
}

function AppSidebar({ open, onClose, user, pathname }: AppSidebarProps) {
  return (
    <aside
      className={`fixed inset-y-0 start-0 z-40 flex w-64 flex-col border-e border-line bg-surface transition-transform lg:static ${
        open ? "" : "max-lg:translate-x-full max-lg:ltr:-translate-x-full"
      }`}
    >
      <div className="flex h-16 items-center justify-between gap-2 border-b border-line px-5">
        <Link href={visibleNavItems(user.permissions)[0]?.href ?? "/"} className="flex flex-col leading-tight" onClick={onClose}>
          <span className="text-lg font-bold text-brand">{t("app.name")}</span>
          <span className="text-xs text-muted">{t("app.tagline")}</span>
        </Link>
        <button
          type="button"
          className="rounded-md p-1 text-muted hover:bg-canvas lg:hidden"
          aria-label={t("app.closeMenu")}
          onClick={onClose}
        >
          <X className="size-5" />
        </button>
      </div>
      <nav className="flex-1 overflow-y-auto p-3">
        <ul className="space-y-1">
          {visibleNavItems(user.permissions).map(({ href, labelKey, icon: Icon, exact }) => {
            const active = exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  onClick={onClose}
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
  );
}

interface AppHeaderProps {
  openMenu: () => void;
  displayName: string;
  roleNames: string;
  onLogout: () => void | Promise<void>;
}

function AppHeader({ openMenu, displayName, roleNames, onLogout }: AppHeaderProps) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur lg:px-8">
      <button
        type="button"
        className="rounded-md p-1.5 text-muted hover:bg-canvas lg:hidden"
        aria-label={t("app.openMenu")}
        onClick={openMenu}
      >
        <Menu className="size-5" />
      </button>
      <div className="ms-auto flex items-center gap-3">
        <div className="text-end leading-tight">
          <div className="text-sm font-semibold">{displayName}</div>
          <div className="text-xs text-muted">{roleNames || t("auth.noRoles")}</div>
        </div>
        <span className="flex size-9 items-center justify-center rounded-full bg-brand-soft text-brand">
          <User className="size-5" aria-hidden />
        </span>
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
    </header>
  );
}
