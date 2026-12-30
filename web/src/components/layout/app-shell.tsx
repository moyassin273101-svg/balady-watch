"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { PreviousSessionNotice } from "@/components/robot/previous-session-notice";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { canOpenPage } from "@/lib/page-permissions";
import { useAuth } from "@/providers/auth-provider";
import { translate as t } from "@/i18n/provider";
import { AppHeader } from "./app-header";
import { visibleNavItems } from "./nav";
import { SignInScreen } from "./sign-in-screen";

/**
 * App frame (Deraah brand): the white top bar, then the page on the canvas with 32px padding.
 * Uses the i18n `translate` directly so it renders outside the Refine context.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { status, user, error, login, logout } = useAuth();

  // The OIDC callback pages must render without the top bar and without the sign-in gate.
  if (pathname.startsWith("/auth")) return <>{children}</>;
  if (status === "loading") return <LoadingScreen />;
  if (status === "unauthenticated" || !user) return <SignInScreen error={error} onLogin={login} />;

  const displayName = user.display_name ?? user.email;
  const roleNames = [...new Set(user.roles.map((grant) => grant.role))]
    .map((role) => t(`roles.${role}`, role))
    .join(" · ");

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader
        items={visibleNavItems(user.permissions)}
        pathname={pathname}
        displayName={displayName}
        roleNames={roleNames}
        onLogout={logout}
      />
      <PreviousSessionNotice />
      {/* A page the user may not open is never rendered, so it makes no API call. */}
      <main className="flex-1 p-4 lg:p-8">
        {canOpenPage(user.permissions, pathname) ? children : <NoPermissionState />}
      </main>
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
