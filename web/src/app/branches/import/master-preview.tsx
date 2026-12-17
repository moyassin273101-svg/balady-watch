"use client";

import { useTranslate } from "@refinedev/core";
import { Check, ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, INPUT, Notice } from "@/components/ui/form-bits";
import { EmptyState } from "@/components/ui/screen-state";
import { firstFilter, MASTER_FILTERS, pageOfMasterRows, type MasterFilter } from "@/lib/master-import";
import type { MasterImportCounts, MasterImportPreview } from "@/types";

import { MasterRowsTable } from "./master-rows";

const GROUPS: readonly (readonly (keyof MasterImportCounts)[])[] = [
  ["rows", "valid", "invalid", "rows_with_warnings"],
  ["branches_create", "branches_update", "branches_unchanged"],
  ["licenses_new_license", "licenses_supersede", "licenses_unchanged", "licenses_skip", "licenses_hijri_only", "licenses_invalid"],
];
const ALERT: ReadonlySet<keyof MasterImportCounts> = new Set(["invalid", "licenses_invalid", "licenses_hijri_only"]);

/** The counts of a preview or of a finished import: rows, branches, licenses. */
export function MasterCounts({ counts }: { counts: MasterImportCounts }) {
  const t = useTranslate();
  return (
    <div className="space-y-2">
      {GROUPS.map((keys) => (
        <dl key={keys[0]} className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {keys.map((key) => (
            <div key={key} className={`rounded-lg border border-line p-3 ${ALERT.has(key) && counts[key] > 0 ? "bg-danger-soft" : "bg-surface"}`}>
              <dt className="text-xs text-muted">{t(`masterImport.counts.${key}`)}</dt>
              <dd className="mt-1 text-xl font-bold tabular-nums">{counts[key]}</dd>
            </div>
          ))}
        </dl>
      ))}
    </div>
  );
}

interface MasterPreviewProps {
  preview: MasterImportPreview;
  pending: boolean;
  onCommit: () => void;
  onRestart: () => void;
}

/** What each row would do, before anything is written; the refused rows with their reasons. */
export function MasterPreviewView({ preview, pending, onCommit, onRestart }: MasterPreviewProps) {
  const t = useTranslate();
  const [filter, setFilter] = useState<MasterFilter>(firstFilter(preview));
  const [page, setPage] = useState(1);
  const shown = pageOfMasterRows(preview.rows, filter, page);
  const nothingToWrite = preview.counts.valid === 0;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">{t("licenseImport.previewOf", { name: preview.filename })}</p>
      <MasterCounts counts={preview.counts} />
      {preview.notices.map((notice, index) => <Notice key={`${index}-${notice}`} tone="warning">{notice}</Notice>)}
      {preview.counts.invalid > 0 && <Notice tone="warning">{t("licenseImport.invalidNotice", { count: preview.counts.invalid })}</Notice>}
      {preview.missing_columns.length > 0 && <Notice tone="info">{t("masterImport.missingColumns", { columns: preview.missing_columns.join("، ") })}</Notice>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-muted">
          {t("licenseImport.show")}
          <select value={filter} onChange={(e) => (setFilter(e.target.value as MasterFilter), setPage(1))} className={`${INPUT} w-auto`}>
            {MASTER_FILTERS.map((value) => <option key={value} value={value}>{t(`masterImport.filters.${value}`)}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={onRestart} disabled={pending} className={BTN_SECONDARY}>{t("licenseImport.otherFile")}</button>
          <button type="button" onClick={onCommit} disabled={pending || nothingToWrite} title={nothingToWrite ? t("licenseImport.nothingValid") : undefined} className={BTN_PRIMARY}>
            {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
            {t("licenseImport.commit", { count: preview.counts.valid })}
          </button>
        </div>
      </div>
      {shown.total === 0 ? <EmptyState message={t("licenseImport.noRows")} /> : <MasterRowsTable rows={shown.rows} />}
      {shown.pages > 1 && (
        <nav className="flex items-center justify-between gap-3 text-sm">
          <span className="text-muted">{t("assets.pageOf", { page: shown.page, pages: shown.pages })}</span>
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => setPage(shown.page - 1)} disabled={shown.page <= 1} className={BTN_SECONDARY}>
              <ChevronRight className="size-4" aria-hidden />
              {t("assets.prev")}
            </button>
            <button type="button" onClick={() => setPage(shown.page + 1)} disabled={shown.page >= shown.pages} className={BTN_SECONDARY}>
              {t("assets.next")}
              <ChevronLeft className="size-4" aria-hidden />
            </button>
          </div>
        </nav>
      )}
    </div>
  );
}
