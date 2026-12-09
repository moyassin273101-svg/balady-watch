"use client";

import { useList, useTranslate } from "@refinedev/core";
import { SquareKanban, Table2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { formatDate } from "@/lib/datetime";
import { toneFromDaysLeft, type StatusTone } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { CaseItem, CaseState } from "@/types";

/** Kanban column order (published CaseState values). */
const COLUMNS: CaseState[] = ["open", "in_progress", "waiting_human", "escalated", "closed", "cancelled"];

type View = "kanban" | "table";

/** Closed and cancelled cases are healthy; escalated ones are at least orange. */
function caseTone(c: CaseItem): StatusTone {
  if (c.state === "closed" || c.state === "cancelled") return "ok";
  const tone = toneFromDaysLeft(c.days_left);
  return c.state === "escalated" && (tone === "ok" || tone === "warning") ? "escalated" : tone;
}

export function CaseBoard() {
  const t = useTranslate();
  const [view, setView] = useState<View>("kanban");
  const { result, query } = useList<CaseItem>({ resource: "cases", pagination: { mode: "off" } });

  return (
    <section>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t("cases.title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("cases.subtitle")}</p>
        </div>
        <div className="flex items-center gap-4">
          {query.isSuccess && (
            <span className="text-sm font-medium text-muted">
              {(result.total ?? 0) > result.data.length
                ? t("cases.showingOf", { shown: result.data.length, count: result.total })
                : t("cases.total", { count: result.total })}
            </span>
          )}
          <div role="tablist" className="inline-flex rounded-lg border border-line bg-surface p-1">
            {(
              [
                ["kanban", "cases.viewKanban", SquareKanban],
                ["table", "cases.viewTable", Table2],
              ] as const
            ).map(([key, label, Icon]) => (
              <button
                key={key}
                role="tab"
                type="button"
                aria-selected={view === key}
                onClick={() => setView(key)}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium ${
                  view === key ? "bg-brand text-white" : "text-muted hover:text-ink"
                }`}
              >
                <Icon className="size-4" aria-hidden />
                {t(label)}
              </button>
            ))}
          </div>
        </div>
      </header>

      {query.isLoading && <LoadingState />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.isSuccess && result.data.length === 0 && <EmptyState message={t("cases.none")} hint={t("cases.noneHint")} />}
      {query.isSuccess &&
        result.data.length > 0 &&
        (view === "kanban" ? <Kanban cases={result.data} /> : <CaseTable cases={result.data} />)}
    </section>
  );
}

function Kanban({ cases }: { cases: CaseItem[] }) {
  const t = useTranslate();
  return (
    <div className="flex gap-4 overflow-x-auto pb-4">
      {COLUMNS.map((state) => {
        const items = cases.filter((c) => c.state === state).sort((a, b) => a.days_left - b.days_left);
        return (
          <div key={state} className="flex w-72 shrink-0 flex-col rounded-xl bg-line/50 p-3">
            <h2 className="mb-3 flex items-center justify-between px-1 text-sm font-semibold">
              {t(`caseStates.${state}`)}
              <span className="rounded-full bg-surface px-2 py-0.5 text-xs text-muted">{items.length}</span>
            </h2>
            <ul className="space-y-2">
              {items.length === 0 && <li className="px-1 py-4 text-center text-xs text-muted">{t("cases.emptyColumn")}</li>}
              {items.map((c) => (
                <CaseCard key={c.id} c={c} />
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

function CaseCard({ c }: { c: CaseItem }) {
  const t = useTranslate();
  const tone = caseTone(c);
  return (
    <li className={`rounded-lg border border-line border-s-4 bg-surface shadow-sm ${TONE_CLASSES[tone].border}`}>
      <Link href={`/cases/${c.id}`} className="block p-3 transition-colors hover:bg-canvas/60">
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <span className="font-mono" dir="ltr">{c.ref}</span>
          <span>{c.branch_code}</span>
        </div>
        <p className="mt-1 text-sm font-semibold">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)}</p>
        <p className="text-xs text-muted">{c.branch_name}</p>
        {c.current_step && (
          <p className="mt-2 flex items-center gap-1.5 text-xs">
            <StepTypeIcon type={c.current_step.type} className="size-3.5 text-muted" />
            {c.current_step.name}
          </p>
        )}
        <div className="mt-2 flex items-center justify-between gap-2">
          <StatusBadge tone={tone}>{daysLeftText(c.days_left, t)}</StatusBadge>
          <span className="truncate text-xs text-muted">
            {c.current_step?.assignee?.name ?? t("cases.unassigned")}
          </span>
        </div>
      </Link>
    </li>
  );
}

function CaseTable({ cases }: { cases: CaseItem[] }) {
  const t = useTranslate();
  const rows = [...cases].sort((a, b) => a.days_left - b.days_left);
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-start text-xs text-muted">
          <tr>
            {["number", "branch", "asset", "state", "currentStep", "assignee", "expiry"].map((col) => (
              <th key={col} scope="col" className="px-4 py-3 text-start font-medium">
                {t(`cases.${col}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((c) => {
            const tone = caseTone(c);
            return (
              <tr key={c.id} className="hover:bg-canvas/60">
                <td className="px-4 py-3 font-mono text-xs" dir="ltr">{c.ref}</td>
                <td className="px-4 py-3">
                  {c.branch_name} <span className="text-xs text-muted">({c.branch_code})</span>
                </td>
                <td className="px-4 py-3">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)}</td>
                <td className="px-4 py-3">{t(`caseStates.${c.state}`, c.state)}</td>
                <td className="px-4 py-3">{c.current_step?.name ?? "—"}</td>
                <td className="px-4 py-3">{c.current_step?.assignee?.name ?? t("cases.unassigned")}</td>
                <td className="px-4 py-3">
                  <div className="flex flex-col items-start gap-1">
                    <StatusBadge tone={tone}>{daysLeftText(c.days_left, t)}</StatusBadge>
                    <span className="text-xs text-muted">{formatDate(c.expiry_date)}</span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
