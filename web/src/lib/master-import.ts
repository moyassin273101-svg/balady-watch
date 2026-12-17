"use client";

import { ApiError, apiDownload, apiFetch, INVALID_INPUT_MESSAGE } from "./api";
import { importFileIssue } from "./license-import";
import type { MasterImportPreview, MasterImportResult, MasterImportRow } from "@/types";

/**
 * The master sheet import (docs/features/branches.md §5): one row per branch with all its
 * licenses. Upload → preview (POST /imports/master, nothing written) → commit
 * (POST /imports/master/{id}/commit, all or none). The file rules are the license import's
 * (.xlsx, 5 MB); the commit's failures are read as there (`importFailure`).
 */

export const MASTER_TEMPLATE_FILENAME = "master-sheet-template.xlsx";

export async function downloadMasterTemplate(): Promise<Blob> {
  return apiDownload("/imports/master/template");
}

export async function previewMaster(file: File): Promise<MasterImportPreview> {
  if (importFileIssue(file)) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const form = new FormData();
  form.append("file", file);
  return (await apiFetch<MasterImportPreview>("/imports/master", { method: "POST", body: form })).data;
}

export async function commitMaster(importId: number): Promise<MasterImportResult> {
  return (await apiFetch<MasterImportResult>(`/imports/master/${importId}/commit`, { method: "POST" })).data;
}

/** A license of the row was skipped because the sheet gave only a Hijri date. */
export function hasHijriOnly(row: MasterImportRow): boolean {
  return row.licenses.some((license) => license.hijri_only);
}

export function hasWarnings(row: MasterImportRow): boolean {
  return row.warnings.length > 0 || row.licenses.some((license) => license.warnings.length > 0);
}

export const MASTER_FILTERS = ["all", "invalid", "create", "update", "unchanged", "hijri", "warnings"] as const;
export type MasterFilter = (typeof MASTER_FILTERS)[number];

export function matchesMasterFilter(row: MasterImportRow, filter: MasterFilter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "invalid":
      return !row.valid;
    case "hijri":
      return hasHijriOnly(row);
    case "warnings":
      return hasWarnings(row);
    default:
      return row.valid && row.branch_action === filter;
  }
}

export const MASTER_PAGE_SIZE = 20;

/** One page of the filtered rows; a page past the end shows the last one. */
export function pageOfMasterRows(rows: readonly MasterImportRow[], filter: MasterFilter, page: number) {
  const matching = rows.filter((row) => matchesMasterFilter(row, filter));
  const pages = Math.max(1, Math.ceil(matching.length / MASTER_PAGE_SIZE));
  const current = Math.min(Math.max(1, page), pages);
  const start = (current - 1) * MASTER_PAGE_SIZE;
  return { rows: matching.slice(start, start + MASTER_PAGE_SIZE), total: matching.length, page: current, pages };
}

/** The filter a preview opens on: the refused rows first when there are any. */
export function firstFilter(preview: Pick<MasterImportPreview, "counts">): MasterFilter {
  if (preview.counts.invalid > 0) return "invalid";
  return preview.counts.licenses_hijri_only > 0 ? "hijri" : "all";
}
