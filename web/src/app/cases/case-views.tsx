"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { CaseTypeBadge } from "@/components/cases/case-type-badge";
import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { boardStates } from "@/lib/case-filters";
import { formatDate } from "@/lib/datetime";
import { toneFromDaysLeft, type StatusTone } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { CaseItem } from "@/types";

/** Closed and cancelled cases are healthy; escalated ones are at least orange. */
function caseTone(c: CaseItem): StatusTone {
  if (c.state === "closed" || c.state === "cancelled") return "ok";
  const tone = toneFromDaysLeft(c.days_left);
  return c.state === "escalated" && (tone === "ok" || tone === "warning") ? "escalated" : tone;
}

export function Kanban({ cases }: { cases: CaseItem[] }) {
  const t = useTranslate();
  return (
    <div className="flex gap-4 overflow-x-auto pb-4">
      {boardStates(cases).map((state) => {
        const items = cases.filter((c) => c.state === state).sort((a, b) => a.days_left - b.days_left);
        return (
          <div key={state} className="flex w-72 shrink-0 flex-col rounded-xl bg-line/50 p-3">
            <h2 className="mb-3 flex items-center justify-between px-1 text-sm font-semibold">
              {t(`caseStates.${state}`, state)}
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
    <li className={`rounded-xl border border-line border-s-4 bg-surface shadow-sm ${TONE_CLASSES[tone].border}`}>
      <Link href={`/cases/${c.id}`} className="block p-3 transition-colors hover:bg-canvas/60">
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <span className="font-mono" dir="ltr">{c.ref}</span>
          <span>{c.branch_code}</span>
        </div>
        <p className="mt-1 text-sm font-semibold">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)} <CaseTypeBadge trigger={c.trigger} /></p>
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

export function CaseTable({ cases }: { cases: CaseItem[] }) {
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
              <tr key={c.id} className="relative hover:bg-canvas/60">
                <td className="px-4 py-3 font-mono text-xs" dir="ltr">
                  {/* A real link (Tab + Enter); its ::after covers the row, so a click anywhere opens the case. */}
                  <Link
                    href={`/cases/${c.id}`}
                    className="rounded-sm underline-offset-2 after:absolute after:inset-0 hover:underline focus-visible:outline-none focus-visible:after:rounded-md focus-visible:after:outline focus-visible:after:-outline-offset-2 focus-visible:after:outline-brand"
                  >
                    {c.ref}
                  </Link>
                </td>
                <td className="px-4 py-3">
                  {c.branch_name} <span className="text-xs text-muted">({c.branch_code})</span>
                </td>
                <td className="px-4 py-3">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)} <CaseTypeBadge trigger={c.trigger} /></td>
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
