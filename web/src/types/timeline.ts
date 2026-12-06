import type { StepType } from "./provisional";

/**
 * Presentation-only state for a case timeline row. This is not the API contract's
 * `TimelineState`: `active` and `not_started` are derived for display, while the API
 * sends task states plus `upcoming` for steps that have not been reached.
 */
export type TimelineUiState = "done" | "active" | "not_started" | "skipped" | "upcoming";

/** A step row rendered in the case timeline (demo data until GET /cases/{id} exists). */
export interface TimelineStepView {
  seq: number;
  name: string;
  type: StepType;
  state: TimelineUiState;
  assignee: string | null;
  /** ISO date-time for finished steps. */
  at: string | null;
}
