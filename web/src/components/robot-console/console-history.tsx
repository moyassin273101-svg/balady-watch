"use client";

import { useTranslate } from "@refinedev/core";

import { Card } from "@/components/robot/diagnostics-card";
import { EmptyState } from "@/components/ui/screen-state";
import { riyadhTime } from "@/lib/datetime";
import type { ConsoleHistoryItem, ConsoleRun } from "@/lib/robot-console-state";

const OUTCOME_CLASS = {
  running: "bg-brand-soft text-brand-dark",
  finished: "bg-ok-soft text-ok-ink",
  faulted: "bg-danger-soft text-danger-ink",
  stopped: "bg-warning-soft text-warning-ink",
} as const;

/** What this device started since the page was opened: the running process first. */
export function ConsoleHistory({ current, history }: { current: ConsoleRun | null; history: ConsoleHistoryItem[] }) {
  const t = useTranslate();
  if (!current && history.length === 0) {
    return <EmptyState message={t("robotConsole.history.empty")} hint={t("robotConsole.history.emptyHint")} />;
  }
  const rows = [
    ...(current ? [{ ...current, outcome: "running" as const, at: current.startedAt }] : []),
    ...history.map((item) => ({ ...item, at: item.endedAt })),
  ];
  return (
    <Card title={t("robotConsole.history.title")}>
      <ul className="divide-y divide-line text-sm">
        {rows.map((row) => (
          <li
            key={`${row.runId}-${row.outcome}-${row.at.getTime()}`}
            aria-current={row.outcome === "running" ? "true" : undefined}
            className="flex flex-wrap items-center justify-between gap-2 py-2"
          >
            <span>
              <span dir="ltr" className="font-mono">
                {row.processName}
              </span>{" "}
              {t("robotConsole.history.run", { run: row.runId })}
            </span>
            <span className="flex items-center gap-2">
              <span className="text-muted">{riyadhTime(row.at)}</span>
              <span className={`rounded-full px-2 py-0.5 text-xs ${OUTCOME_CLASS[row.outcome]}`}>
                {t(`robotConsole.history.${row.outcome}`)}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
