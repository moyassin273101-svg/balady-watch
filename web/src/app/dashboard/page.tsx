"use client";

import { useCustom, useTranslate } from "@refinedev/core";
import { AlarmClock, Files, SquareKanban, UserCheck, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import type { DashboardSummary } from "@/types";

interface Kpi {
  href: string;
  labelKey: string;
  hintKey: string;
  icon: LucideIcon;
  value: number;
  iconClass: string;
}

/** The four KPI cards of a summary, each linking to the screen that explains its number. */
function kpiCards(summary: DashboardSummary): Kpi[] {
  return [
    {
      href: "/assets",
      labelKey: "dashboard.assetsInWindow",
      hintKey: "dashboard.assetsInWindowHint",
      icon: Files,
      value: summary.in_renewal_window,
      iconClass: "bg-warning-soft text-warning-ink",
    },
    {
      href: "/cases",
      labelKey: "dashboard.activeCases",
      hintKey: "dashboard.activeCasesHint",
      icon: SquareKanban,
      value: summary.cases_active,
      iconClass: "bg-brand-soft text-brand",
    },
    {
      href: "/tasks",
      labelKey: "dashboard.overdue",
      hintKey: "dashboard.overdueHint",
      icon: AlarmClock,
      value: summary.tasks_overdue,
      iconClass: "bg-danger-soft text-danger-ink",
    },
    {
      href: "/tasks",
      labelKey: "dashboard.waitingHumans",
      hintKey: "dashboard.waitingHumansHint",
      icon: UserCheck,
      value: summary.tasks_waiting_human,
      iconClass: "bg-escalated-soft text-escalated-ink",
    },
  ];
}

export default function DashboardPage() {
  const t = useTranslate();
  const { result, query } = useCustom<DashboardSummary>({ url: "/dashboard/summary", method: "get" });
  const summary = result.data;

  const cards = summary ? kpiCards(summary) : [];

  return (
    <section>
      <header className="mb-6">
        <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("dashboard.subtitle")}</p>
      </header>

      {query.isLoading && <LoadingState />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}

      {query.isSuccess && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map((card) => <KpiCard key={card.labelKey} {...card} />)}
        </div>
      )}
      {summary && summary.suspended + summary.cancelled > 0 && (
        <Link href="/assets" className="mt-4 block rounded-lg bg-danger-soft px-4 py-3 text-sm font-medium text-danger-ink">
          {t("dashboard.blockedLicenses", { suspended: summary.suspended, cancelled: summary.cancelled })}
        </Link>
      )}
      {query.isSuccess && cards.every((card) => card.value === 0) && (
        <div className="mt-6">
          <EmptyState message={t("dashboard.allClear")} hint={t("dashboard.allClearHint")} />
        </div>
      )}
    </section>
  );
}

function KpiCard({ href, labelKey, hintKey, icon: Icon, value, iconClass }: Kpi) {
  const t = useTranslate();
  return (
    <Link href={href} className="rounded-xl border border-line bg-surface p-5 shadow-sm transition-colors hover:border-brand">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-muted">{t(labelKey)}</p>
          <p className="mt-2 text-3xl font-bold tabular-nums">{value}</p>
        </div>
        <span className={`flex size-10 shrink-0 items-center justify-center rounded-lg ${iconClass}`}>
          <Icon className="size-5" aria-hidden />
        </span>
      </div>
      <p className="mt-3 text-xs text-muted">{t(hintKey)}</p>
    </Link>
  );
}
