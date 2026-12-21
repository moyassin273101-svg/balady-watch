"use client";

import { useTranslate } from "@refinedev/core";
import { Ban, RefreshCw, RotateCw } from "lucide-react";

import { pillClass, type PillTone } from "@/components/ui/status-pill";
import { formatDateTime } from "@/lib/datetime";
import { clientStatus, type ClientStatus } from "@/lib/robot-clients";
import type { RobotClientOut } from "@/types";

const HEADS = ["key", "name", "actions", "status", "expires", "lastUsed"] as const;
const TONE: Record<ClientStatus, PillTone> = { active: "ok", revoked: "danger", expired: "neutral" };
const SMALL_BTN = "inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas disabled:opacity-60";

interface RobotClientsTableProps {
  rows: RobotClientOut[];
  onRefresh: () => void;
  onRotate: (client: RobotClientOut) => void;
  onRevoke: (client: RobotClientOut) => void;
}

/** The tenant's robot clients. The list endpoint has no token, so none is ever shown here. */
export function RobotClientsTable({ rows, onRefresh, onRotate, onRevoke }: RobotClientsTableProps) {
  const t = useTranslate();
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <h2 className="text-base font-semibold">{t("robotClients.title")}</h2>
        <button type="button" onClick={onRefresh} className={SMALL_BTN}>
          <RefreshCw className="size-4" aria-hidden />
          {t("robotClients.refresh")}
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-canvas text-xs text-muted">
            <tr>
              {HEADS.map((head) => (
                <th key={head} scope="col" className="whitespace-nowrap px-4 py-3 text-start font-medium">
                  {t(`robotClients.columns.${head}`)}
                </th>
              ))}
              <th scope="col" className="whitespace-nowrap px-4 py-3 text-end font-medium">
                {t("robotClients.columns.manage")}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((row) => (
              <ClientRow key={row.key} row={row} onRotate={onRotate} onRevoke={onRevoke} />
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={HEADS.length + 1} className="px-4 py-8 text-center text-muted">
                  {t("robotClients.empty")}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ClientRow({ row, onRotate, onRevoke }: { row: RobotClientOut; onRotate: (c: RobotClientOut) => void; onRevoke: (c: RobotClientOut) => void }) {
  const t = useTranslate();
  const status = clientStatus(row);
  return (
    <tr className="hover:bg-canvas/60">
      <td className="px-4 py-3 font-mono text-xs" dir="ltr">{row.key}</td>
      <td className="px-4 py-3">{row.display_name_ar}</td>
      <td className="px-4 py-3">
        <ul className="space-y-0.5">
          {row.actions.map((action) => (
            <li key={action}>{t(`robotClients.actions.${action}`, action)}</li>
          ))}
        </ul>
      </td>
      <td className="px-4 py-3">
        <span className={pillClass(TONE[status])}>{t(`robotClients.status.${status}`)}</span>
      </td>
      <td className="whitespace-nowrap px-4 py-3">{formatDateTime(row.expires_at)}</td>
      <td className="whitespace-nowrap px-4 py-3">{row.last_used_at ? formatDateTime(row.last_used_at) : t("robotClients.neverUsed")}</td>
      <td className="px-4 py-3 text-end">
        {status !== "revoked" && (
          <div className="inline-flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => onRotate(row)} className={SMALL_BTN}>
              <RotateCw className="size-3.5" aria-hidden />
              {t("robotClients.rotate")}
            </button>
            <button type="button" onClick={() => onRevoke(row)} className={`${SMALL_BTN} text-danger-ink`}>
              <Ban className="size-3.5" aria-hidden />
              {t("robotClients.revoke")}
            </button>
          </div>
        )}
      </td>
    </tr>
  );
}
