"use client";

import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { visibleNavItems } from "@/components/layout/nav";
import { translate as t } from "@/i18n/provider";
import { useAuth } from "@/providers/auth-provider";

/**
 * The one "no permission" page of every guarded screen, inside the app shell (Arabic, RTL):
 * shown by the shell for a page the user may not open (lib/page-permissions.ts) and by
 * ErrorState when the API answers 403. No retry button: asking again changes nothing.
 * It links to the first page the user may open. Uses `translate` directly, so it also
 * renders outside the Refine context.
 */
export function NoPermissionState() {
  const pathname = usePathname();
  const { user } = useAuth();
  const home = visibleNavItems(user?.permissions ?? []).find((item) => item.href !== pathname);
  return (
    <section role="alert" className="rounded-xl border border-dashed border-line bg-surface p-8 text-center">
      <ShieldAlert className="mx-auto size-8 text-muted" aria-hidden />
      <h1 className="mt-3 text-xl font-bold text-ink">{t("app.noPermissionTitle")}</h1>
      <p className="mt-1 text-sm text-muted">{t("app.noPermissionBody")}</p>
      {home && (
        <Link
          href={home.href}
          className="mt-4 inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-canvas"
        >
          {t("app.noPermissionGoTo", { page: t(home.labelKey) })}
        </Link>
      )}
    </section>
  );
}
