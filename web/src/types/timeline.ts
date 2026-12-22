import type { StepType } from "./index";

/**
 * Presentation-only state for a case timeline row.
 * `active`, `not_started` and `upcoming` are UI-derived;
 * the real states are TaskOut["state"].
 * The API contract has no `TimelineState` yet.
 */
export type TimelineUiState = "done" | "active" | "not_started" | "skipped" | "upcoming" | "unknown";

/** A step row rendered in the case timeline (demo data until GET /cases/{id} exists). */
export interface TimelineStepView {
  seq: number;
  name: string;
  type: StepType;
  state: TimelineUiState;
  /** The task state as the API sent it: the label of a state the web does not know. */
  rawState: string;
  assignee: string | null;
  /** Who finished a done step (`TaskOut.completed_by`); null for a robot or the system. */
  completedBy: string | null;
  /** ISO date-time for finished steps. */
  at: string | null;
  /** The outcome a finished branching step reported (renewal v4: closure, transfer, ...). */
  outcome: string | null;
  /** The API's waiting text while a Masar reply step waits. */
  waiting: string | null;
}
