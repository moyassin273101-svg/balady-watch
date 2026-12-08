"use client";

import { AlertTriangle, ArrowRight, Clock, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useTranslate } from "@refinedev/core";

import type { RobotDefinitionOut } from "@/types";

interface RobotDefinitionsTableProps {
  definitions: RobotDefinitionOut[];
}

export function RobotDefinitionsTable({ definitions }: RobotDefinitionsTableProps) {
  const t = useTranslate();

  return (
    <div className="rounded-xl border border-line bg-surface overflow-hidden">
      <div className="flex items-center justify-between border-b border-line bg-surface/50 px-4 py-3">
        <h2 className="text-base font-semibold">{t("robot.manage.title")}</h2>
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
          onClick={() => window.location.reload()}
        >
          <RefreshCw className="size-4" aria-hidden />
          {t("robot.manage.refresh")}
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-canvas text-start text-xs text-muted">
            <tr>
              {[
                "robot.manage.columns.name",
                "robot.manage.columns.process",
                "robot.manage.columns.action",
                "robot.manage.columns.step",
                "robot.manage.columns.account",
                "robot.manage.columns.lastRobotVersion",
                "robot.manage.columns.lastContractVersion",
                "robot.manage.columns.status",
              ].map((col) => (
                <th key={col} scope="col" className="px-4 py-3 whitespace-nowrap">
                  {t(col)}
                </th>
              ))}
              <th scope="col" className="px-4 py-3 whitespace-nowrap text-xs text-muted">
                {t("robot.manage.columns.contractWarning")}
              </th>
              <th scope="col" className="px-4 py-3 text-right whitespace-nowrap text-xs text-muted">
                {t("robot.manage.columns.action")}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {definitions.map((d) => (
              <tr key={d.key} className="hover:bg-canvas/60">
                <td className="px-4 py-3 font-mono text-xs" dir="ltr">
                  {d.key}
                </td>
                <td className="px-4 py-3">{d.display_name_ar}</td>
                <td className="px-4 py-3 font-mono text-xs" dir="ltr">
                  {d.process_name}
                </td>
                <td className="px-4 py-3" dir="ltr">{d.action}</td>
                <td className="px-4 py-3" dir="ltr">{d.step_key}</td>
                <td className="px-4 py-3" dir="ltr">{d.account_key}</td>
                <td className="px-4 py-3" dir="ltr">
                  {d.last_robot_version ?? "—"}
                </td>
                <td className="px-4 py-3" dir="ltr">
                  {d.last_contract_version ?? "—"}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                      d.is_active ? "bg-ok-soft text-ok-ink" : "bg-danger-soft text-danger-ink"
                    }`}
                  >
                    {d.is_active ? (
                      <span className="size-2 animate-pulse rounded-full bg-ok" aria-hidden />
                    ) : (
                      <Clock className="size-2" aria-hidden />
                    )}
                    {d.is_active ? t("robot.manage.active") : t("robot.manage.inactive")}
                  </span>
                </td>
                {d.contract_warning ? (
                  <td className="px-4 py-3">
                    <span className="inline-flex items-center gap-1 rounded-lg border border-warning-soft bg-warning-soft px-2 py-1 text-xs text-warning-ink">
                      <AlertTriangle className="size-4" aria-hidden />
                      {t("robot.manage.contractWarning")}
                    </span>
                  </td>
                ) : (
                  <td className="px-4 py-3" />
                )}
                <td className="px-4 py-3 text-right">
                  <Link
                    href={`/admin/robots/${d.key}`}
                    className="rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
                  >
                    {t("robot.manage.edit")}
                    <ArrowRight className="size-3.5 ml-1" aria-hidden />
                  </Link>
                </td>
              </tr>
            ))}
            {definitions.length === 0 && (
              <tr>
                <td colSpan={10} className="px-4 py-8 text-center text-muted">
                  {t("robot.manage.noDefinitions")}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
