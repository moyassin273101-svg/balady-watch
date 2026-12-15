"use client";

import { ApiError, apiDownload, apiFetch, INVALID_INPUT_MESSAGE } from "./api";
import { importFile } from "@/schemas/forms";
import type { ImportPreview, ImportResult, ImportRow } from "@/types";

import { firstIssue, type FieldIssue } from "./validation";

/**
 * Excel import of licenses (docs/features/license-intake.md): upload an .xlsx, read the
 * preview (what each row would do and why a row is invalid), then commit the valid rows.
 * The preview writes nothing; the commit is all or none.
 */

export const IMPORT_ACCEPT = ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
export const TEMPLATE_FILENAME = "licenses-import-template.xlsx";

/** The message key of a file that cannot be an import sheet, or null. */
export function importFileIssue(file: Pick<File, "name" | "size">): FieldIssue | null {
  return firstIssue(importFile.safeParse({ name: file.name, size: file.size }));
}

/** GET /imports/licenses/template: the sheet with the header row the import expects. */
export async function downloadTemplate(): Promise<Blob> {
  return apiDownload("/imports/licenses/template");
}

/** Hand a file the API served to the browser's download, then release it. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  // Released after the browser has started the download (revoking at once can cancel it).
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** POST /imports/licenses: parse and plan. Nothing is written. */
export async function previewImport(file: File): Promise<ImportPreview> {
  if (importFileIssue(file)) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const form = new FormData();
  form.append("file", file);
  return (await apiFetch<ImportPreview>("/imports/licenses", { method: "POST", body: form })).data;
}

/** POST /imports/{id}/commit: writes the valid rows in one transaction. */
export async function commitImport(importId: number): Promise<ImportResult> {
  return (await apiFetch<ImportResult>(`/imports/${importId}/commit`, { method: "POST" })).data;
}

export const ROW_FILTERS = ["all", "valid", "invalid", "new_license", "supersede", "unchanged", "new_branch"] as const;
export type RowFilter = (typeof ROW_FILTERS)[number];

export function matchesRowFilter(row: ImportRow, filter: RowFilter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "valid":
      return row.valid;
    case "invalid":
      return !row.valid;
    case "new_branch":
      return row.new_branch;
    default:
      return row.valid && row.action === filter;
  }
}

export const IMPORT_PAGE_SIZE = 25;

/** One page of the filtered rows; a page past the end shows the last one. */
export function pageOfRows(rows: readonly ImportRow[], filter: RowFilter, page: number) {
  const matching = rows.filter((row) => matchesRowFilter(row, filter));
  const pages = Math.max(1, Math.ceil(matching.length / IMPORT_PAGE_SIZE));
  const current = Math.min(Math.max(1, page), pages);
  const start = (current - 1) * IMPORT_PAGE_SIZE;
  return { rows: matching.slice(start, start + IMPORT_PAGE_SIZE), total: matching.length, page: current, pages };
}

/** What a failed commit or re-read means for the screen. */
export type ImportFailure = "changed" | "expired" | "other";

/**
 * By the API's code (docs/features/license-intake.md "Codes"): `import_changed` = the data
 * changed since the preview, `import_expired` = the preview expired; both: upload again.
 * Any other refusal (a robot busy on a replaced license's case, …) keeps the preview, so the
 * commit can be tried again; a repeated commit answers the saved result.
 */
export function importFailure(error: unknown): ImportFailure {
  const code = error instanceof ApiError ? error.code : null;
  if (code === "import_changed") return "changed";
  return code === "import_expired" ? "expired" : "other";
}
