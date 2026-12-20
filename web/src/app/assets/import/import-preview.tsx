"use client";

import { useTranslate } from "@refinedev/core";
import { Check, ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, INPUT, Notice } from "@/components/ui/form-bits";
import { EmptyState } from "@/components/ui/screen-state";
import { formatDate } from "@/lib/datetime";
import { pageOfRows, ROW_FILTERS, type RowFilter } from "@/lib/license-import";
import type { ImportCounts, ImportPreview, ImportRow } from "@/types";
import { pillClass } from "@/components/ui/status-pill";

const COUNT_KEYS = ["rows", "valid", "invalid", "new_licenses", "superseded", "unchanged", "new_branches"] as const;

/** The counts of a preview or of a finished import; invalid rows stand out when there are any. */
export function CountTiles({ counts }: { counts: ImportCounts }) {
  const t = useTranslate();
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
      {COUNT_KEYS.map((key) => (
        <div key={key} className={`rounded-lg border border-line p-3 ${key === "invalid" && counts.invalid > 0 ? "bg-danger-soft" : "bg-surface"}`}>
          <dt className="text-xs text-muted">{t(`licenseImport.counts.${key}`)}</dt>
          <dd className="mt-1 text-xl font-bold">{counts[key]}</dd>
        </div>
      ))}
    </dl>
  );
}

interface ImportPreviewProps {
  preview: ImportPreview;
  pending: boolean;
  onCommit: () => void;
  onRestart: () => void;
}

/** What each row would do, before anything is written; only the valid rows are committed. */
export function ImportPreviewView({ preview, pending, onCommit, onRestart }: ImportPreviewProps) {
  const t = useTranslate();
  const [filter, setFilter] = useState<RowFilter>(preview.counts.invalid > 0 ? "invalid" : "all");
  const [page, setPage] = useState(1);
  const shown = pageOfRows(preview.rows, filter, page);
  const nothingToWrite = preview.counts.valid === 0;

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">{t("licenseImport.previewOf", { name: preview.filename })}</p>
      <CountTiles counts={preview.counts} />
      {preview.counts.invalid > 0 && <Notice tone="warning">{t("licenseImport.invalidNotice", { count: preview.counts.invalid })}</Notice>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-muted">
          {t("licenseImport.show")}
          <select value={filter} onChange={(e) => (setFilter(e.target.value as RowFilter), setPage(1))} className={`${INPUT} w-auto`}>
            {ROW_FILTERS.map((value) => (
              <option key={value} value={value}>
                {t(`licenseImport.filters.${value}`)}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={onRestart} disabled={pending} className={BTN_SECONDARY}>
            {t("licenseImport.otherFile")}
          </button>
          <button type="button" onClick={onCommit} disabled={pending || nothingToWrite} title={nothingToWrite ? t("licenseImport.nothingValid") : undefined} className={BTN_PRIMARY}>
            {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
            {t("licenseImport.commit", { count: preview.counts.valid })}
          </button>
        </div>
      </div>
      {shown.total === 0 ? <EmptyState message={t("licenseImport.noRows")} /> : <RowsTable rows={shown.rows} />}
      {shown.pages > 1 && <Pager page={shown.page} pages={shown.pages} setPage={setPage} />}
    </div>
  );
}

function RowsTable({ rows }: { rows: ImportRow[] }) {
  const t = useTranslate();
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-xs text-muted">
          <tr>
            {["row", "branch", "kind", "number", "expiry", "result"].map((col) => (
              <th key={col} scope="col" className="whitespace-nowrap px-3 py-2 text-start font-medium">
                {t(`licenseImport.columns.${col}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr key={row.row} className={row.valid ? "" : "bg-danger-soft/40"}>
              <td className="px-3 py-2 text-muted">{row.row}</td>
              <td className="px-3 py-2">
                {row.branch_name} <span className="text-xs text-muted">({row.branch_code})</span>
                {row.new_branch && <span className={`ms-2 ${pillClass("brand")}`}>{t("licenseImport.newBranch")}</span>}
              </td>
              <td className="whitespace-nowrap px-3 py-2">{row.kind ? t(`assetKinds.${row.kind}`, row.kind) : "—"}</td>
              <td className="whitespace-nowrap px-3 py-2 font-mono text-xs" dir="ltr">{row.number ?? "—"}</td>
              <td className="whitespace-nowrap px-3 py-2">{row.expiry_date ? formatDate(row.expiry_date) : "—"}</td>
              <td className="px-3 py-2"><RowOutcome row={row} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A valid row says what the commit does; an invalid one lists the API's Arabic reasons. */
function RowOutcome({ row }: { row: ImportRow }) {
  const t = useTranslate();
  if (row.valid) return <span className="text-ok-ink">{row.action ? t(`licenseImport.actions.${row.action}`, row.action) : "—"}</span>;
  return (
    <ul className="list-disc ps-4 text-danger-ink">
      {(row.reasons.length > 0 ? row.reasons : [t("licenseImport.invalidRow")]).map((reason, index) => (
        <li key={`${index}-${reason}`}>{reason}</li>
      ))}
    </ul>
  );
}

function Pager({ page, pages, setPage }: { page: number; pages: number; setPage: (page: number) => void }) {
  const t = useTranslate();
  return (
    <nav className="flex items-center justify-between gap-3 text-sm">
      <span className="text-muted">{t("assets.pageOf", { page, pages })}</span>
      <div className="flex items-center gap-2">
        <button type="button" onClick={() => setPage(page - 1)} disabled={page <= 1} className={BTN_SECONDARY}>
          <ChevronRight className="size-4" aria-hidden />
          {t("assets.prev")}
        </button>
        <button type="button" onClick={() => setPage(page + 1)} disabled={page >= pages} className={BTN_SECONDARY}>
          {t("assets.next")}
          <ChevronLeft className="size-4" aria-hidden />
        </button>
      </div>
    </nav>
  );
}
