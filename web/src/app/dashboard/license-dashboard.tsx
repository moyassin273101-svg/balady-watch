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
import { loadDashboard, type DashboardData } from "@/lib/dashboard-api";
import { regionParam } from "@/lib/license-dashboard";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

/** The side column (440px on wide screens): by region, by kind, then the renewal cases. */
function SidePanels({ data, region, onRegion }: { data: DashboardData; region: string | null; onRegion: (code: string) => void }) {
  const t = useTranslate();
  return (
    <div className="space-y-4">
      {data.regions.length > 0 && (
        <section className={`${PANEL} p-5`} aria-labelledby="regions-title">
          <h2 id="regions-title" className="text-base font-bold">{t("licenseDashboard.byRegion")}</h2>
          <p className="mb-3 text-xs text-muted">{t("licenseDashboard.byRegionHint")}</p>
          <StackedBars groups={data.regions} selected={region} onSelect={onRegion} />
        </section>
      )}
      {data.regions.length > 0 && (
        <section className={`${PANEL} p-5`} aria-labelledby="kinds-title">
          <h2 id="kinds-title" className="mb-3 text-base font-bold">{t("licenseDashboard.byKind")}</h2>
          <StackedBars groups={data.dashboard.by_kind} />
        </section>
      )}
      <CasesSummary cases={data.dashboard.cases} />
    </div>
  );
}

/**
 * The page (GET /dashboard/licenses and the action list): the cards, then «تحتاج تدخّل» wide on
 * the start side and the counts by region, by kind and the cases on the other.
 */
function Counts({ region, setRegion }: { region: string | null; setRegion: (code: string | null) => void }) {
  const t = useTranslate();
  const data = useLoad(() => loadDashboard(region), region ?? "");
  const dashboard = data.data?.dashboard ?? null;
  return (
    <>
      <DashboardHeader scope={dashboard?.scope ?? null} asOf={dashboard?.generated_at ?? null} region={region} onClear={() => setRegion(null)} />
      {data.loading && <LoadingState />}
      {data.error && <ErrorState error={data.error} onRetry={data.reload} />}
      {dashboard && (dashboard.total === 0 ? (
        <EmptyState message={t("licenseDashboard.empty")} hint={t("licenseDashboard.emptyHint")} />
      ) : (
        <>
          <StatusCards totals={dashboard.totals} total={dashboard.total} region={region} />
          <BandLegend />
        </>
      ))}
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1fr)_440px]">
        <ActionList key={`actions:${region ?? ""}`} region={region} />
        {data.data && <SidePanels data={data.data} region={region} onRegion={(code) => setRegion(code === region ? null : code)} />}
      </div>
    </>
  );
}

/** «لوحة التحكم»: the status of every license in the user's scope, and what needs a person. */
export function LicenseDashboardPage() {
  const { status, user } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const region = regionParam(useSearchParams().get("region"));
  const setRegion = (code: string | null): void => router.replace(code ? `${pathname}?region=${encodeURIComponent(code)}` : pathname);

  if (status === "loading") return <LoadingState />;
  if (!can(user?.permissions, "assets", "read")) return <NoPermissionState />;
  return (
    <section className="space-y-4">
      <Counts region={region} setRegion={setRegion} />
    </section>
  );
}
