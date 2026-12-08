"use client";

import { AlertTriangle, ArrowRight, RefreshCw } from "lucide-react";
import { useTranslate } from "@refinedev/core";

import type { RobotDefinitionOut } from "@/types";

interface RobotDefinitionsTableProps {
  definitions: RobotDefinitionOut[];
  onEdit: (key: string) => void;
  onRefresh: () => void;
}

export function RobotDefinitionsTable({
  definitions,
  onEdit,
  onRefresh,
}: RobotDefinitionsTableProps) {
  const t = useTranslate();
  return (
    <div className="rounded-xl border border-line bg-surface overflow-hidden">
      <div className="flex items-center justify-between border-b border-line bg-surface/50 px-4 py-3">
        <h2 className="text-base font-semibold">{t("robot.manage.title")}</h2>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
        >
          <RefreshCw className="size-4" aria-hidden />
          {t("robot.manage.refresh")}
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-canvas text-start text-xs text-muted">
            <tr>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.key")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.name")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.process")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.action")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.step")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.account")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.lastRobotVersion")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.lastContractVersion")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.status")}</th>
              <th scope="col" className="px-4 py-3 whitespace-nowrap">{t("robot.manage.columns.contractWarning")}</th>
              <th scope="col" className="px-4 py-3 text-end whitespace-nowrap text-xs text-muted">
                {t("robot.manage.columns.edit")}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {definitions.map((d) => (
              <RobotDefinitionRow key={d.key} d={d} onEdit={onEdit} />
            ))}
            {definitions.length === 0 && (
              <tr>
                <td colSpan={11} className="px-4 py-8 text-center text-muted">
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

function RobotDefinitionRow({
  d,
  onEdit,
}: {
  d: RobotDefinitionOut;
  onEdit: (key: string) => void;
}) {
  const t = useTranslate();
  return (
    <tr className="hover:bg-canvas/60">
      <td className="px-4 py-3 font-mono text-xs" dir="ltr">{d.key}</td>
      <td className="px-4 py-3">{d.display_name_ar}</td>
      <td className="px-4 py-3 font-mono text-xs" dir="ltr">{d.process_name}</td>
      <td className="px-4 py-3" dir="ltr">{d.action}</td>
      <td className="px-4 py-3" dir="ltr">{d.step_key}</td>
      <td className="px-4 py-3" dir="ltr">{d.account_key}</td>
      <td className="px-4 py-3" dir="ltr">{d.last_robot_version ?? "—"}</td>
      <td className="px-4 py-3" dir="ltr">{d.last_contract_version ?? "—"}</td>
      <td className="px-4 py-3">
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
            d.is_active ? "bg-ok-soft text-ok-ink" : "bg-danger-soft text-danger-ink"
          }`}
        >
          {d.is_active ? (
            <span className="size-2 animate-pulse rounded-full bg-ok" aria-hidden />
          ) : (
            <span className="size-2 text-muted" aria-hidden />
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
      <td className="px-4 py-3 text-end">
        <button
          type="button"
          onClick={() => onEdit(d.key)}
          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
        >
          {t("robot.manage.edit")}
          <ArrowRight className="size-3.5 ms-1" aria-hidden />
        </button>
      </td>
    </tr>
  );
}
