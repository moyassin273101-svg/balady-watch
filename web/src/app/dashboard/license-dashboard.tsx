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

function Panels({ data, region, onRegion }: { data: DashboardData; region: string | null; onRegion: (code: string) => void }) {
  const t = useTranslate();
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className={`${PANEL} p-4`} aria-labelledby="regions-title">
        <h2 id="regions-title" className="text-base font-bold">{t("licenseDashboard.byRegion")}</h2>
        <p className="mb-3 text-xs text-muted">{t("licenseDashboard.byRegionHint")}</p>
        <StackedBars groups={data.regions} selected={region} onSelect={onRegion} />
      </section>
      <section className={`${PANEL} p-4`} aria-labelledby="kinds-title">
        <h2 id="kinds-title" className="mb-3 text-base font-bold">{t("licenseDashboard.byKind")}</h2>
        <StackedBars groups={data.dashboard.by_kind} />
      </section>
    </div>
  );
}

/** The counts (GET /dashboard/licenses): cards, groups and the cases summary of the same branches. */
function Counts({ region, setRegion }: { region: string | null; setRegion: (code: string | null) => void }) {
  const t = useTranslate();
  const data = useLoad(() => loadDashboard(region), region ?? "");
  const dashboard = data.data?.dashboard ?? null;
  return (
    <>
      <DashboardHeader scope={dashboard?.scope ?? null} asOf={dashboard?.generated_at ?? null} region={region} onClear={() => setRegion(null)} />
      {data.loading && <LoadingState />}
      {data.error && <ErrorState error={data.error} onRetry={data.reload} />}
      {data.data && dashboard && (
        <>
          {dashboard.total === 0 ? (
            <EmptyState message={t("licenseDashboard.empty")} hint={t("licenseDashboard.emptyHint")} />
          ) : (
            <>
              <StatusCards totals={dashboard.totals} total={dashboard.total} region={region} />
              <BandLegend />
            </>
          )}
          {data.data.regions.length > 0 && <Panels data={data.data} region={region} onRegion={(code) => setRegion(code === region ? null : code)} />}
          <CasesSummary cases={dashboard.cases} />
        </>
      )}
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
      <ActionList key={`actions:${region ?? ""}`} region={region} />
    </section>
  );
}
