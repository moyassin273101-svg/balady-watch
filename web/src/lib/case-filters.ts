import type { CaseState } from "@/types";

/** Case states in board order (published CaseState values). */
export const CASE_STATES: CaseState[] = ["open", "in_progress", "waiting_human", "escalated", "closed", "cancelled"];

/** Asset kinds offered as a filter (the same list as the assets screen). */
export const CASE_KINDS = ["balady", "civil_defense", "commercial_register", "signboard", "other"] as const;

/** What the user picked on the cases screen; "all" = no filter. */
export interface CaseFilterState {
  state: string;
  branch: string;
  kind: string;
}

export const NO_CASE_FILTER: CaseFilterState = { state: "all", branch: "all", kind: "all" };

type EqFilter = { field: string; operator: "eq"; value: string };

/**
 * The server-side filters of GET /cases (`state`, `branch_code`, `asset_kind`). A value that
 * is not a known state or kind is dropped instead of being sent.
 */
export function buildCaseFilters(filter: CaseFilterState): EqFilter[] {
  const items: EqFilter[] = [];
  if ((CASE_STATES as string[]).includes(filter.state)) {
    items.push({ field: "state", operator: "eq", value: filter.state });
  }
  if (filter.branch !== "all" && filter.branch.trim() !== "") {
    items.push({ field: "branch_code", operator: "eq", value: filter.branch });
  }
  if ((CASE_KINDS as readonly string[]).includes(filter.kind)) {
    items.push({ field: "asset_kind", operator: "eq", value: filter.kind });
  }
  return items;
}

/**
 * The board's columns: the known states in order, then any state the API sent that the web
 * does not know yet (shown under its own code), so no case disappears from the board.
 */
export function boardStates(cases: readonly { state: string }[]): string[] {
  const known: string[] = CASE_STATES;
  const others = [...new Set(cases.map((c) => c.state))].filter((state) => !known.includes(state)).sort();
  return [...known, ...others];
}
