"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronDown, ChevronLeft } from "lucide-react";
import { Fragment, useState } from "react";

import { actionLabel, entityLabel } from "./audit-labels";
import { PILL, PILL_TONE } from "@/components/ui/status-pill";
import { fieldChanges } from "@/lib/audit-log";
import { formatDateTime } from "@/lib/datetime";
import type { AuditEntryOut } from "@/types";

const OUTCOME_STYLE: Record<string, string> = {
  success: PILL_TONE.ok,
  denied: PILL_TONE.escalated,
  failed: PILL_TONE.danger,
};

function Details({ entry }: { entry: AuditEntryOut }) {
  const t = useTranslate();
  const changes = fieldChanges(entry);
  return (
    <div className="space-y-2 bg-canvas px-4 py-3 text-sm">
      {entry.request_id && (
        <p className="text-muted">
          {t("audit.requestId")}: <span className="font-mono text-xs text-ink" dir="ltr">{entry.request_id}</span>
        </p>
      )}
      {changes.length === 0 ? (
        <p className="text-muted">{t("audit.noDetails")}</p>
      ) : (
        <table className="w-full text-start text-xs">
          <thead className="text-muted">
            <tr>
              <th className="py-1 text-start font-medium">{t("audit.field")}</th>
              <th className="py-1 text-start font-medium">{t("audit.before")}</th>
              <th className="py-1 text-start font-medium">{t("audit.after")}</th>
            </tr>
          </thead>
          <tbody>
            {changes.map((change) => (
              <tr key={change.key} className="border-t border-line align-top">
                <td className="py-1 pe-3"><span className="font-mono" dir="ltr">{change.key}</span></td>
                <td className="py-1 pe-3 break-all"><span className="font-mono" dir="ltr">{change.before || "—"}</span></td>
                <td className="py-1 break-all"><span className="font-mono" dir="ltr">{change.after || "—"}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function Row({ entry }: { entry: AuditEntryOut }) {
  const t = useTranslate();
  const [open, setOpen] = useState(false);
  const Icon = open ? ChevronDown : ChevronLeft;
  return (
    <Fragment>
      <tr className="border-t border-line align-top">
        <td className="whitespace-nowrap px-3 py-2 text-muted">{formatDateTime(entry.at)}</td>
        <td className="px-3 py-2 break-all" dir="auto">{entry.actor}</td>
        <td className="px-3 py-2">
          <span className="block">{actionLabel(entry.action, t)}</span>
          <span className="block font-mono text-xs text-muted" dir="ltr">{entry.action}</span>
        </td>
        <td className="px-3 py-2">
          {entityLabel(entry.entity, t)}
          {entry.entity_id && (
            <>
              {" "}
              <span className="font-mono text-xs text-muted" dir="ltr">#{entry.entity_id}</span>
            </>
          )}
        </td>
        <td className="px-3 py-2">
          <span className={`${PILL} ${Object.hasOwn(OUTCOME_STYLE, entry.outcome) ? OUTCOME_STYLE[entry.outcome] : PILL_TONE.neutral}`}>
            {t(`audit.outcomes.${entry.outcome}`, entry.outcome)}
          </span>
        </td>
        <td className="px-3 py-2">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline"
          >
            <Icon className="size-4" aria-hidden /> {t("audit.details")}
          </button>
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={6} className="p-0">
            <Details entry={entry} />
          </td>
        </tr>
      )}
    </Fragment>
  );
}

/** The entries, newest first; each row opens what it changed. */
export function AuditTable({ entries }: { entries: AuditEntryOut[] }) {
  const t = useTranslate();
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-muted">
          <tr>
            {(["at", "actor", "action", "entity", "outcome", "details"] as const).map((column) => (
              <th key={column} scope="col" className="px-3 py-2 text-start font-medium">{t(`audit.columns.${column}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => <Row key={entry.id} entry={entry} />)}
        </tbody>
      </table>
    </div>
  );
}
