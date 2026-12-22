"use client";

import { useTranslate } from "@refinedev/core";
import { GitBranch } from "lucide-react";
import { useState } from "react";

import { NoPermissionState } from "@/components/ui/no-permission-state";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { can } from "@/lib/permissions";
import { listRenewalVersions } from "@/lib/renewal-versions";
import { useAuth } from "@/providers/auth-provider";
import type { RenewalVersionOut } from "@/types";

import { VersionRow } from "./version-row";

function VersionList({ rows }: { rows: RenewalVersionOut[] }) {
  const t = useTranslate();
  // A saved kind replaces the loaded row without asking for the whole list again.
  const [saved, setSaved] = useState<Record<string, RenewalVersionOut>>({});
  // The saved row replaces the old one (and the «حفظ» that opened the dialog): it takes the focus.
  const [focusKind, setFocusKind] = useState<string | null>(null);
  if (rows.length === 0) return <EmptyState message={t("renewalVersions.empty")} />;
  return (
    <ul className="space-y-4">
      {rows.map((loaded) => {
        const row = saved[loaded.template_kind] ?? loaded;
        return (
          <VersionRow
            key={`${row.template_kind}:${row.version}`}
            row={row}
            focusOnMount={focusKind === row.template_kind}
            onSaved={(next) => {
              setSaved((old) => ({ ...old, [next.template_kind]: next }));
              setFocusKind(next.template_kind);
            }}
          />
        );
      })}
    </ul>
  );
}

/** «إصدار مسار التجديد»: tenant-wide admins only (`case_settings:manage`); the API refuses others (403). */
export function RenewalVersions() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "case_settings", "manage");
  const rows = useLoad(() => (allowed ? listRenewalVersions() : Promise.resolve([])), allowed ? "versions" : "none");

  if (status === "loading") return <LoadingState />;
  // The app shell already guards this page (lib/page-permissions.ts); kept as a second check.
  if (!allowed) return <NoPermissionState />;
  return (
    <section className="space-y-6">
      <header>
        <div className="inline-flex items-center gap-2">
          <GitBranch className="size-5" aria-hidden />
          <h1 className="text-2xl font-bold">{t("renewalVersions.title")}</h1>
        </div>
        <p className="mt-1 max-w-3xl text-sm text-muted">{t("renewalVersions.subtitle")}</p>
      </header>
      {rows.loading && <LoadingState />}
      {rows.error && <ErrorState error={rows.error} onRetry={rows.reload} />}
      {rows.data && <VersionList rows={rows.data} />}
    </section>
  );
}
