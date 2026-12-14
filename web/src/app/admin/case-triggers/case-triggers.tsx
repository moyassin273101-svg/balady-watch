"use client";

import { useTranslate } from "@refinedev/core";
import { Workflow } from "lucide-react";
import { useState } from "react";

import { NoPermissionState } from "@/components/ui/no-permission-state";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { listCaseTriggers } from "@/lib/case-triggers";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";
import type { CaseTriggerOut } from "@/types";

import { TriggerRow } from "./trigger-row";

const HEADS = ["kind", "situation", "template", "robot", "enabled", "lastChange"] as const;

function TriggersTable({ rows }: { rows: CaseTriggerOut[] }) {
  const t = useTranslate();
  // A saved row replaces the loaded one without asking for the whole list again.
  const [saved, setSaved] = useState<Record<number, CaseTriggerOut>>({});
  if (rows.length === 0) return <EmptyState message={t("caseTriggers.empty")} />;
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="text-start text-xs text-muted">
          <tr>
            {HEADS.map((head) => (
              <th key={head} scope="col" className="px-3 py-2 text-start font-medium">
                {t(`caseTriggers.${head}`)}
              </th>
            ))}
            <th scope="col" className="px-3 py-2" />
          </tr>
        </thead>
        <tbody>
          {rows.map((loaded) => {
            const row = saved[loaded.id] ?? loaded;
            return <TriggerRow key={`${row.id}:${row.updated_at}`} row={row} onSaved={(next) => setSaved((old) => ({ ...old, [next.id]: next }))} />;
          })}
        </tbody>
      </table>
    </div>
  );
}

/** «ربط الروبوتات بحالات الرخص»: tenant-wide admins only (`case_triggers:manage`). */
export function CaseTriggers() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "case_triggers", "manage");
  const triggers = useLoad(() => (allowed ? listCaseTriggers() : Promise.resolve([])), allowed ? "triggers" : "none");

  if (status === "loading") return <LoadingState />;
  // The app shell already guards this page (lib/page-permissions.ts); kept as a second check.
  if (!allowed) return <NoPermissionState />;
  return (
    <section className="space-y-6">
      <header>
        <div className="inline-flex items-center gap-2">
          <Workflow className="size-5" aria-hidden />
          <h1 className="text-2xl font-bold">{t("caseTriggers.title")}</h1>
        </div>
        <p className="mt-1 max-w-3xl text-sm text-muted">{t("caseTriggers.subtitle")}</p>
      </header>
      {triggers.loading && <LoadingState />}
      {triggers.error && <ErrorState error={triggers.error} onRetry={triggers.reload} />}
      {triggers.data && <TriggersTable rows={triggers.data} />}
    </section>
  );
}
