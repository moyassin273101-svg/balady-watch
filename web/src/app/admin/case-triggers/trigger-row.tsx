"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { BTN_PRIMARY, BTN_SECONDARY, INPUT } from "@/components/ui/form-bits";
import { changeLines, robotsFor, ROBOT_REGISTRY_PAGE, takesRobot, templateOf, withTemplate } from "@/lib/case-triggers";
import { formatDateTime } from "@/lib/datetime";
import type { CaseTriggerOut } from "@/types";

import { ConfirmChangeDialog } from "./confirm-change-dialog";
import { useTriggerRow, type TriggerRowState } from "./use-trigger-row";

const LINK = "font-semibold text-brand underline";

/** The robot of the chosen template: the API's active, compatible robots, or where to add one. */
function RobotCell({ row, state, label }: { row: CaseTriggerOut; state: TriggerRowState; label: string }) {
  const t = useTranslate();
  const { draft } = state;
  if (!takesRobot(row, draft.template_key)) {
    return (
      <p className="text-xs text-muted">
        {t("caseTriggers.registryRobots")}{" "}
        <Link href={ROBOT_REGISTRY_PAGE} className={LINK}>
          {t("caseTriggers.registryLink")}
        </Link>
      </p>
    );
  }
  const robots = robotsFor(row, draft.template_key);
  // A linked robot the API no longer offers (disabled) stays selectable only as what it is.
  const stale = draft.robot_definition_id !== null && !robots.some((robot) => robot.id === draft.robot_definition_id);
  return (
    <div className="space-y-1">
      <select
        aria-label={label}
        className={INPUT}
        disabled={state.pending}
        value={draft.robot_definition_id ?? ""}
        onChange={(event) => state.change({ ...draft, robot_definition_id: event.target.value ? Number(event.target.value) : null })}
      >
        <option value="">{t("caseTriggers.noRobot")}</option>
        {stale && <option value={draft.robot_definition_id ?? ""}>{t("caseTriggers.robotOff")}</option>}
        {robots.map((robot) => (
          <option key={robot.id} value={robot.id}>
            {robot.display_name_ar}
          </option>
        ))}
      </select>
      {stale && !row.robot_usable && <p className="text-xs text-warning-ink">{t("caseTriggers.robotUnusable")}</p>}
      {robots.length === 0 && (
        <p className="text-xs text-muted">
          {t("caseTriggers.noRobots", { step: templateOf(row, draft.template_key)?.robot_step_key ?? "" })}{" "}
          <Link href={ROBOT_REGISTRY_PAGE} className={LINK}>
            {t("caseTriggers.addRobot")}
          </Link>
        </p>
      )}
    </div>
  );
}

function RowActions({ state }: { state: TriggerRowState }) {
  const t = useTranslate();
  if (!state.changed) return null;
  return (
    <div className="flex flex-wrap justify-end gap-2">
      <button type="button" onClick={state.undo} disabled={state.pending} className={BTN_SECONDARY}>
        {t("caseTriggers.undo")}
      </button>
      <button type="button" onClick={state.ask} disabled={state.pending || state.issue !== null} className={BTN_PRIMARY}>
        {t("caseTriggers.save")}
      </button>
    </div>
  );
}

/** One link: license kind × situation → template, robot, enabled. Saved alone, after a confirmation. */
export function TriggerRow({ row, onSaved }: { row: CaseTriggerOut; onSaved: (next: CaseTriggerOut) => void }) {
  const t = useTranslate();
  const state = useTriggerRow(row, onSaved);
  const { draft } = state;
  const subject = `${row.asset_kind_ar} • ${row.trigger_ar}`;
  const labels = { noRobot: t("caseTriggers.noRobot"), robotOff: t("caseTriggers.robotOff"), on: t("caseTriggers.on"), off: t("caseTriggers.off") };
  const problem = state.failure ?? (state.issue ? t(state.issue) : null);
  return (
    <tr className={`border-t border-line align-top ${state.changed ? "bg-warning-soft/40" : ""}`}>
      <th scope="row" className="px-3 py-3 text-start font-medium">{row.asset_kind_ar}</th>
      <td className="px-3 py-3">{row.trigger_ar}</td>
      <td className="min-w-48 px-3 py-3">
        <select
          aria-label={`${t("caseTriggers.template")}: ${subject}`}
          className={INPUT}
          disabled={state.pending}
          value={draft.template_key}
          onChange={(event) => state.change(withTemplate(row, draft, event.target.value))}
        >
          {row.templates.map((template) => (
            <option key={template.key} value={template.key}>
              {template.name_ar}
            </option>
          ))}
        </select>
      </td>
      <td className="min-w-52 px-3 py-3">
        <RobotCell row={row} state={state} label={`${t("caseTriggers.robot")}: ${subject}`} />
      </td>
      <td className="px-3 py-3">
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" role="switch" className="size-4 accent-brand" disabled={state.pending} checked={draft.enabled} onChange={(event) => state.change({ ...draft, enabled: event.target.checked })} />
          <span>{draft.enabled ? t("caseTriggers.on") : t("caseTriggers.off")}</span>
        </label>
        {!draft.enabled && <p className="mt-1 max-w-48 text-xs text-muted">{t("caseTriggers.offHint")}</p>}
      </td>
      <td className="px-3 py-3 text-xs text-muted">
        {row.updated_by ? (<>{row.updated_by}<br />{formatDateTime(row.updated_at)}</>) : t("caseTriggers.neverChanged")}
      </td>
      <td className="px-3 py-3">
        <RowActions state={state} />
        {problem && <p role="alert" className="mt-2 max-w-56 text-xs text-danger-ink">{problem}</p>}
        {state.asking && (
          <ConfirmChangeDialog subject={subject} lines={changeLines(row, draft, labels)} pending={state.pending} onConfirm={state.confirm} onClose={state.closeQuestion} />
        )}
      </td>
    </tr>
  );
}
