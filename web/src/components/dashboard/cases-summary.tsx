"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import type { DashboardCases as Summary } from "@/types";

import { PANEL } from "./band-style";

/**
 * «حالات التجديد»: three figures over the same branches as the counts (the chosen region too),
 * each leading to the screen that lists them. Every running case counts, also suspension and
 * cancellation cases, not only renewals.
 */
export function CasesSummary({ cases }: { cases: Summary }) {
  const t = useTranslate();
  const items = [
    { key: "active", value: cases.active, href: "/cases", tone: "text-brand" },
    { key: "overdue", value: cases.overdue_tasks, href: "/tasks", tone: "text-danger" },
    { key: "escalated", value: cases.escalated, href: "/cases", tone: "text-escalated-ink" },
  ];
  return (
    <section className={`${PANEL} p-4`} aria-labelledby="cases-title">
      <h2 id="cases-title" className="mb-3 text-base font-bold">{t("licenseDashboard.casesTitle")}</h2>
      <div className="grid grid-cols-3 gap-3">
        {items.map((item) => (
          <Link key={item.key} href={item.href} className="rounded-lg border border-line p-3 hover:border-brand">
            <p className="text-xs text-muted">{t(`licenseDashboard.cases.${item.key}`)}</p>
            <p className={`mt-1 text-2xl font-bold tabular-nums ${item.tone}`}>{item.value}</p>
          </Link>
        ))}
      </div>
    </section>
  );
}
