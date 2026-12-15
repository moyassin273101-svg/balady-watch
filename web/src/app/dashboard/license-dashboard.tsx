"use client";

import { useTranslate } from "@refinedev/core";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { ActionList } from "@/components/dashboard/action-list";
import { PANEL } from "@/components/dashboard/band-style";
import { CasesSummary } from "@/components/dashboard/cases-summary";
import { DashboardHeader } from "@/components/dashboard/dashboard-header";
import { StatusCards } from "@/components/dashboard/status-cards";
import { BandLegend, StackedBars } from "@/components/dashboard/stacked-bars";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { loadDashboard, NO_REGION, type DashboardData } from "@/lib/dashboard-source";
import { Notice } from "@/components/ui/form-bits";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

const REGION = /^[A-Za-z0-9_][A-Za-z0-9_-]{0,31}$/;

function Panels({ data, region, onRegion }: { data: DashboardData; region: string | null; onRegion: (code: string) => void }) {
  const t = useTranslate();
  const { dashboard } = data;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className={`${PANEL} p-4`} aria-labelledby="regions-title">
        <h2 id="regions-title" className="text-base font-bold">{t("licenseDashboard.byRegion")}</h2>
        <p className="mb-3 text-xs text-muted">{t("licenseDashboard.byRegionHint")}</p>
        <StackedBars groups={dashboard.by_region} selected={region} onSelect={onRegion} fixed={NO_REGION} />
      </section>
      <section className={`${PANEL} p-4`} aria-labelledby="kinds-title">
        <h2 id="kinds-title" className="mb-3 text-base font-bold">{t("licenseDashboard.byKind")}</h2>
        <StackedBars groups={dashboard.by_kind} />
      </section>
    </div>
  );
}

/** «لوحة التحكم»: the status of every license in the user's scope, and what needs a person. */
export function LicenseDashboardPage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const asked = useSearchParams().get("region");
  const region = asked && REGION.test(asked) ? asked : null;
  const allowed = can(user?.permissions, "assets", "read");
  const data = useLoad(() => loadDashboard(user?.roles ?? [], region, t("licenseDashboard.noRegion")), `${allowed}:${region ?? ""}`);
  const setRegion = (code: string | null): void => router.replace(code ? `${pathname}?region=${encodeURIComponent(code)}` : pathname);

  if (status === "loading") return <LoadingState />;
  if (!allowed) return <NoPermissionState />;
  const dashboard = data.data?.dashboard ?? null;
  return (
    <section className="space-y-4">
      <DashboardHeader scope={dashboard?.scope ?? null} asOf={dashboard?.as_of ?? null} region={region} onClear={() => setRegion(null)} />
      {data.loading && <LoadingState />}
      {data.error && <ErrorState error={data.error} onRetry={data.reload} />}
      {data.data && dashboard && dashboard.total === 0 && (
        <EmptyState message={t("licenseDashboard.empty")} hint={t("licenseDashboard.emptyHint")} />
      )}
      {data.data && dashboard && dashboard.total > 0 && (
        <>
          {data.data.partial && <Notice tone="warning">{t("licenseDashboard.partial")}</Notice>}
          <StatusCards totals={dashboard.totals} total={dashboard.total} region={region} />
          <BandLegend />
          <Panels data={data.data} region={region} onRegion={(code) => setRegion(code === region ? null : code)} />
          <ActionList key={region ?? ""} actions={data.data.actions} />
          <CasesSummary cases={dashboard.cases} />
        </>
      )}
    </section>
  );
}
