import { apiFetch, buildQuery } from "./api";
import type { ManualStatus } from "./asset-status";
import type { AssetStatusOut, PlannedStep, StatusPreview } from "@/types";

/**
 * The status card's preview: GET /assets/{id}/status-preview (assets:update) says what saving
 * would do. It is information only: it writes nothing, it is asked without the reason, and the
 * save may still be refused (a missing reason is a 422 only on save).
 */
export async function loadStatusPreview(assetId: number, status: ManualStatus): Promise<StatusPreview> {
  return (await apiFetch<StatusPreview>(`/assets/${assetId}/status-preview${buildQuery({ status })}`)).data;
}

/** What the card shows of a preview. */
export interface PreviewView {
  /** The template of the case that opens, or null when none opens (or steps are not shown). */
  opens: string | null;
  steps: PlannedStep[];
  /** What happens to the case already running, as the API says it. */
  running: string | null;
  note: string | null;
}

/**
 * - the current status again, or «نشط»: the note only, never a list of steps;
 * - a case opens: its template and its steps in order;
 * - a case is running: what happens to it;
 * - no case opens: the note.
 */
export function previewView(preview: StatusPreview, current: string, chosen: ManualStatus): PreviewView {
  if (chosen === current || chosen === "active") return { opens: null, steps: [], running: null, note: preview.note };
  const opens = preview.opens_case ? preview.template_label ?? preview.template_key ?? "" : null;
  return {
    opens,
    steps: opens === null ? [] : [...preview.steps].sort((a, b) => a.seq - b.seq),
    running: preview.running_case?.what_happens ?? null,
    note: opens === null ? preview.note : null,
  };
}

/** The link to the case the save opened, or null when it opened none. */
export function openedCaseHref(result: Pick<AssetStatusOut, "opened_case_id">): string | null {
  return result.opened_case_id ? `/cases/${result.opened_case_id}` : null;
}
