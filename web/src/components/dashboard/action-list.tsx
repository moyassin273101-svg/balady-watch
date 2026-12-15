"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { EmptyState } from "@/components/ui/screen-state";
import { assetHref } from "@/lib/asset-status";
import { ACTIONS_PAGE_SIZE, actionPage } from "@/lib/dashboard-source";
import type { ActionItem, ActionReason } from "@/lib/license-dashboard";
import { countText, daysLeftText } from "@/lib/time-text";

import { PANEL } from "./band-style";

const REASON_CLASS: Record<ActionReason, string> = {
  expired_no_case: "bg-danger-soft text-danger-ink",
  expiring_no_case: "bg-danger-soft text-danger-ink",
  suspended: "bg-escalated-soft text-escalated-ink",
  cancelled: "bg-canvas text-muted",
  expired_in_case: "bg-warning-soft text-warning-ink",
};

function ActionRow({ item }: { item: ActionItem }) {
  const t = useTranslate();
  const target = item.case_id !== null
    ? { href: `/cases/${item.case_id}`, label: t("licenseDashboard.openCase") }
    : { href: assetHref({ id: item.asset_id, branch_code: item.branch_code, kind: item.kind }), label: t("licenseDashboard.openLicense") };
  return (
    <tr className="border-t border-line">
      <td className="px-3 py-2.5">
        <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${REASON_CLASS[item.reason]}`}>
          {t(`licenseDashboard.reasons.${item.reason}`)}
        </span>
      </td>
      <td className="px-3 py-2.5">
        {item.branch_name} <span className="text-xs text-muted">({item.branch_code})</span>
      </td>
      <td className="px-3 py-2.5">
        <span className="block">{item.kind_label}</span>
        {item.number && <span className="block font-mono text-xs text-muted" dir="ltr">{item.number}</span>}
      </td>
      <td className="px-3 py-2.5 tabular-nums">{daysLeftText(item.days_left, t)}</td>
      <td className="px-3 py-2.5 text-end">
        <Link href={target.href} className="text-sm font-semibold text-brand hover:underline">
          {target.label}
        </Link>
      </td>
    </tr>
  );
}

/** «تحتاج تدخّل»: ranked, in pages of ten. */
export function ActionList({ actions }: { actions: ActionItem[] }) {
  const t = useTranslate();
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(actions.length / ACTIONS_PAGE_SIZE));
  const current = Math.min(page, pages);
  const { items, total } = actionPage(actions, current);
  return (
    <section className={`${PANEL} p-4`} aria-labelledby="actions-title">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 id="actions-title" className="text-base font-bold">{t("licenseDashboard.actionsTitle")}</h2>
        <span className="text-xs text-muted tabular-nums">{countText("licenseDashboard.actionsCount", total, t)}</span>
      </div>
      {total === 0 ? (
        <EmptyState message={t("licenseDashboard.noActions")} />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted">
                <tr>
                  {(["reason", "branch", "license", "days"] as const).map((head) => (
                    <th key={head} scope="col" className="px-3 py-2 text-start font-medium">{t(`licenseDashboard.columns.${head}`)}</th>
                  ))}
                  <th scope="col" className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>{items.map((item) => <ActionRow key={`${item.reason}:${item.asset_id}`} item={item} />)}</tbody>
            </table>
          </div>
          {pages > 1 && (
            <div className="mt-3 flex items-center justify-end gap-2 text-sm">
              <button type="button" className={BTN_SECONDARY} disabled={current <= 1} onClick={() => setPage(current - 1)} aria-label={t("licenseDashboard.prev")}>
                <ChevronRight className="size-4" aria-hidden />
              </button>
              <span className="tabular-nums text-muted">{t("licenseDashboard.page", { page: current, pages })}</span>
              <button type="button" className={BTN_SECONDARY} disabled={current >= pages} onClick={() => setPage(current + 1)} aria-label={t("licenseDashboard.next")}>
                <ChevronLeft className="size-4" aria-hidden />
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
