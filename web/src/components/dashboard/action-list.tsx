"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { loadActions } from "@/lib/dashboard-api";
import { formatDateTime } from "@/lib/datetime";
import { ACTIONS_PAGE_SIZE, actionHref, isTaskReason } from "@/lib/license-dashboard";
import { countText, daysLeftText } from "@/lib/time-text";
import type { ActionItem, ActionReason } from "@/types";

import { PANEL } from "./band-style";

const REASON_CLASS: Record<ActionReason, string> = {
  expiry_not_updated: "bg-danger-soft text-danger-ink",
  expired_no_case: "bg-danger-soft text-danger-ink",
  expiring_no_case: "bg-danger-soft text-danger-ink",
  suspended: "bg-escalated-soft text-escalated-ink",
  cancelled: "bg-canvas text-muted",
  overdue_task: "bg-danger-soft text-danger-ink",
  waiting_on_person: "bg-warning-soft text-warning-ink",
  expired_in_case: "bg-warning-soft text-warning-ink",
};

function ActionRow({ item }: { item: ActionItem }) {
  const t = useTranslate();
  const when = isTaskReason(item.reason) && item.due_at
    ? t("licenseDashboard.dueAt", { time: formatDateTime(item.due_at) })
    : daysLeftText(item.days_left, t);
  return (
    <tr className="border-t border-line">
      <td className="px-3 py-2.5">
        <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${REASON_CLASS[item.reason]}`}>
          {t(`licenseDashboard.reasons.${item.reason}`, item.reason_label)}
        </span>
      </td>
      <td className="px-3 py-2.5">
        {item.branch_name} <span className="text-xs text-muted">({item.branch_code})</span>
      </td>
      <td className="px-3 py-2.5">
        <span className="block">{item.kind_label}</span>
        {item.number && <span className="block font-mono text-xs text-muted" dir="ltr">{item.number}</span>}
      </td>
      <td className="px-3 py-2.5 tabular-nums">{when}</td>
      <td className="px-3 py-2.5 text-end">
        <Link href={actionHref(item)} className="text-sm font-semibold text-brand hover:underline">
          {t(item.target.type === "case" ? "licenseDashboard.openCase" : "licenseDashboard.openLicense")}
        </Link>
      </td>
    </tr>
  );
}

function ActionTable({ items }: { items: ActionItem[] }) {
  const t = useTranslate();
  return (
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
        <tbody>{items.map((item) => <ActionRow key={`${item.reason}:${item.asset_id}:${item.task_id ?? ""}`} item={item} />)}</tbody>
      </table>
    </div>
  );
}

function Pager({ page, pages, setPage }: { page: number; pages: number; setPage: (page: number) => void }) {
  const t = useTranslate();
  return (
    <div className="mt-3 flex items-center justify-end gap-2 text-sm">
      <button type="button" className={BTN_SECONDARY} disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label={t("licenseDashboard.prev")}>
        <ChevronRight className="size-4" aria-hidden />
      </button>
      <span className="tabular-nums text-muted">{t("licenseDashboard.page", { page, pages })}</span>
      <button type="button" className={BTN_SECONDARY} disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label={t("licenseDashboard.next")}>
        <ChevronLeft className="size-4" aria-hidden />
      </button>
    </div>
  );
}

/**
 * «تحتاج تدخّل»: ranked and paged by the server (GET /dashboard/actions). It loads on its own,
 * so a failed counts request never hides it, and its failure never hides the counts.
 */
export function ActionList({ region }: { region: string | null }) {
  const t = useTranslate();
  const [page, setPage] = useState(1);
  const loaded = useLoad(() => loadActions(region, page), `${region ?? ""}:${page}`);
  const total = loaded.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / ACTIONS_PAGE_SIZE));
  return (
    <section className={`${PANEL} p-4`} aria-labelledby="actions-title">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 id="actions-title" className="text-base font-bold">{t("licenseDashboard.actionsTitle")}</h2>
        {loaded.data && <span className="text-xs text-muted tabular-nums">{countText("licenseDashboard.actionsCount", total, t)}</span>}
      </div>
      {loaded.loading && <LoadingState />}
      {loaded.error && <ErrorState error={loaded.error} onRetry={loaded.reload} />}
      {loaded.data && loaded.data.items.length === 0 && page === 1 && <EmptyState message={t("licenseDashboard.noActions")} />}
      {loaded.data && (loaded.data.items.length > 0 || page > 1) && (
        <>
          {loaded.data.items.length > 0 && <ActionTable items={loaded.data.items} />}
          {pages > 1 || page > 1 ? <Pager page={page} pages={Math.max(pages, page)} setPage={setPage} /> : null}
        </>
      )}
    </section>
  );
}
