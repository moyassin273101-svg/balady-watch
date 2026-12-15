"use client";

import { useTranslate } from "@refinedev/core";
import { X } from "lucide-react";

import { formatDateTime } from "@/lib/datetime";
import type { DashboardScope } from "@/lib/license-dashboard";
import { countText } from "@/lib/time-text";

function scopeText(scope: DashboardScope, t: (key: string, options?: Record<string, unknown>) => string): string {
  if (scope.all) return t("licenseDashboard.scopeAll");
  if (scope.regions.length > 0) return t("licenseDashboard.scopeRegions", { regions: scope.regions.map((region) => region.name).join("، ") });
  return countText("licenseDashboard.scopeBranches", scope.branches, t);
}

/** Title, the scope the numbers cover, and when the server computed them. */
export function DashboardHeader({ scope, asOf, region, onClear }: { scope: DashboardScope | null; asOf: string | null; region: string | null; onClear: () => void }) {
  const t = useTranslate();
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
        {scope && (
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
            <span>{t("licenseDashboard.scope")}: {scopeText(scope, t)}</span>
            {region && (
              <button type="button" onClick={onClear} className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-medium text-brand">
                {t("licenseDashboard.allRegions")}
                <X className="size-3" aria-hidden />
              </button>
            )}
          </p>
        )}
      </div>
      {asOf && <p className="text-xs text-muted">{t("licenseDashboard.asOf", { time: formatDateTime(asOf) })}</p>}
    </header>
  );
}
