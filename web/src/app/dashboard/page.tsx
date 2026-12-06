"use client";

import { useList, useTranslate } from "@refinedev/core";
import { AlarmClock, Files, SquareKanban, UserCheck, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import {
  countActiveCases,
  countInRenewalWindow,
  countOverdueTasks,
  countWaitingOnHumans,
} from "@/lib/kpi";
import type { CaseOut, LicenseOut, TaskOut } from "@/types";

interface Kpi {
  href: string;
  labelKey: string;
  hintKey: string;
  icon: LucideIcon;
  value: number;
  iconClass: string;
}

export default function DashboardPage() {
  const t = useTranslate();
  const [now] = useState(() => new Date());
  const assets = useList<LicenseOut>({ resource: "assets", pagination: { mode: "off" } });
  const cases = useList<CaseOut>({ resource: "cases", pagination: { mode: "off" } });
  const tasks = useList<TaskOut>({ resource: "tasks", pagination: { mode: "off" } });

  const isLoading = assets.query.isLoading || cases.query.isLoading || tasks.query.isLoading;
  const isError = assets.query.isError || cases.query.isError || tasks.query.isError;

  const cards: Kpi[] = [
    {
      href: "/assets",
      labelKey: "dashboard.assetsInWindow",
      hintKey: "dashboard.assetsInWindowHint",
      icon: Files,
      value: countInRenewalWindow(assets.result.data),
      iconClass: "bg-warning-soft text-warning-ink",
    },
    {
      href: "/cases",
      labelKey: "dashboard.activeCases",
      hintKey: "dashboard.activeCasesHint",
      icon: SquareKanban,
      value: countActiveCases(cases.result.data),
      iconClass: "bg-brand-soft text-brand",
    },
    {
      href: "/tasks",
      labelKey: "dashboard.overdue",
      hintKey: "dashboard.overdueHint",
      icon: AlarmClock,
      value: countOverdueTasks(tasks.result.data, now),
      iconClass: "bg-danger-soft text-danger-ink",
    },
    {
      href: "/tasks",
      labelKey: "dashboard.waitingHumans",
      hintKey: "dashboard.waitingHumansHint",
      icon: UserCheck,
      value: countWaitingOnHumans(tasks.result.data),
      iconClass: "bg-escalated-soft text-escalated-ink",
    },
  ];

  return (
    <section>
      <header className="mb-6">
        <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("dashboard.subtitle")}</p>
      </header>

      {isLoading && <p className="text-muted">{t("app.loading")}</p>}
      {isError && <p className="text-danger-ink">{t("app.error")}</p>}

      {!isLoading && !isError && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map(({ href, labelKey, hintKey, icon: Icon, value, iconClass }) => (
            <Link
              key={labelKey}
              href={href}
              className="rounded-xl border border-line bg-surface p-5 shadow-sm transition-colors hover:border-brand"
            >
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
          ))}
        </div>
      )}
    </section>
  );
}
