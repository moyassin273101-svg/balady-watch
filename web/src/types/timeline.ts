import type { StepType } from "./provisional";

/**
 * Presentation-only state for a case timeline row.
 * `active`, `not_started` and `upcoming` are UI-derived;
 * the real states come from the task states in DESIGN.md/provisional.
 * The API contract has no `TimelineState` yet.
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
