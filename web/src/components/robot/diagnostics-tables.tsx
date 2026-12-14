"use client";

import { useTranslate } from "@refinedev/core";

import { formatDateTime } from "@/lib/datetime";
import type { DiagnosticsAccount, DiagnosticsRobot, RobotRunItem } from "@/types";

import { Card } from "./diagnostics-card";

const TH = "px-3 py-2 text-start font-medium text-muted";
const TD = "px-3 py-2";

function runLabel(run: RobotRunItem | null, t: (key: string, fallback?: string) => string): string {
  if (!run) return "—";
  return `${run.case_ref ?? `#${run.id}`} • ${t(`robot.runStatus.${run.status}`, run.status)}`;
}

function EmptyRow({ cols, text }: { cols: number; text: string }) {
  return (
    <tr>
      <td colSpan={cols} className="px-3 py-6 text-center text-muted">
        {text}
      </td>
    </tr>
  );
}

export function AccountsTable({ accounts }: { accounts: DiagnosticsAccount[] }) {
  const t = useTranslate();
  return (
    <Card title={t("robot.diagnostics.accounts")}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line">
              <th className={TH}>{t("robot.diagnostics.account")}</th>
              <th className={TH}>{t("robot.diagnostics.operator")}</th>
              <th className={TH}>{t("robot.diagnostics.nafathOwner")}</th>
              <th className={TH}>{t("robot.diagnostics.active")}</th>
              <th className={TH}>{t("robot.diagnostics.queued")}</th>
              <th className={TH}>{t("robot.diagnostics.lastRun")}</th>
            </tr>
          </thead>
          <tbody>
            {accounts.length === 0 && <EmptyRow cols={6} text={t("robot.diagnostics.noAccounts")} />}
            {accounts.map((account) => (
              <tr key={account.key} className="border-b border-line last:border-0">
                <td className={TD}>{account.display_name_ar}</td>
                <td className={TD}>{account.robot_operator?.name ?? "—"}</td>
                <td className={TD}>{account.nafath_owner?.name ?? "—"}</td>
                <td className={TD}>{runLabel(account.active, t)}</td>
                <td className={TD}>{account.queued_count}</td>
                <td className={TD}>{runLabel(account.last_run, t)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/** "On this PC" cell: only uipath robots run locally; null = the local robot was not reached. */
function localCell(robot: DiagnosticsRobot, localProcesses: string[] | null): string {
  if (robot.provider !== "uipath" || localProcesses === null) return "—";
  return localProcesses.includes(robot.process_name) ? "✓" : "✗";
}

interface RobotsTableProps {
  robots: DiagnosticsRobot[];
  localProcesses: string[] | null;
}

export function RobotsTable({ robots, localProcesses }: RobotsTableProps) {
  const t = useTranslate();
  return (
    <Card title={t("robot.diagnostics.robots")}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line">
              <th className={TH}>{t("robot.diagnostics.robot")}</th>
              <th className={TH}>{t("robot.diagnostics.process")}</th>
              <th className={TH}>{t("robot.diagnostics.provider")}</th>
              <th className={TH}>{t("robot.diagnostics.onThisPc")}</th>
              <th className={TH}>{t("robot.diagnostics.lastStatus")}</th>
            </tr>
          </thead>
          <tbody>
            {robots.length === 0 && <EmptyRow cols={5} text={t("robot.diagnostics.noRobots")} />}
            {robots.map((robot) => (
              <tr key={robot.key} className={`border-b border-line last:border-0 ${robot.is_active ? "" : "opacity-60"}`}>
                <td className={TD}>{robot.display_name_ar}</td>
                <td className={TD} dir="ltr">{robot.process_name}</td>
                <td className={TD} dir="ltr">{`${robot.provider} / ${robot.mode}`}</td>
                <td className={TD}>{localCell(robot, localProcesses)}</td>
                <td className={TD}>
                  {robot.last_status ? t(`robot.runStatus.${robot.last_status}`, robot.last_status) : "—"}
                  {robot.last_error_code && <span className="ms-1 font-mono text-xs" dir="ltr">({robot.last_error_code})</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function FailuresList({ runs }: { runs: RobotRunItem[] }) {
  const t = useTranslate();
  return (
    <Card title={t("robot.diagnostics.failures")}>
      {runs.length === 0 && <p className="text-sm text-muted">{t("robot.diagnostics.noFailures")}</p>}
      <ul className="divide-y divide-line">
        {runs.map((run) => (
          <li key={run.id} className="py-2 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{runLabel(run, t)}</span>
              <span className="text-xs text-muted">{run.finished_at ? formatDateTime(run.finished_at) : "—"}</span>
            </div>
            {run.error && <p className="text-xs text-danger-ink">{run.error}</p>}
            {run.error_code && <p className="font-mono text-xs text-muted" dir="ltr">{run.error_code}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}
