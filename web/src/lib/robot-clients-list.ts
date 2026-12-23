import { mergeClient } from "@/lib/robot-clients";
import type { RobotClientOut } from "@/types";

/**
 * The rows of «توكنات الروبوتات» across refreshes. A refresh that fails keeps the rows already
 * shown (the last list read plus the rows saved on the page since) and the page shows an error
 * banner above them; only a list that arrives replaces them.
 */
export interface ClientList {
  /** The last list read from the API; null until the first one arrives. */
  base: readonly RobotClientOut[] | null;
  /** Rows created, rotated or revoked on the page, merged over `base`. */
  changes: readonly RobotClientOut[];
  /** How many of `changes` were saved before the last refresh asked: the next list has them. */
  cut: number;
}

export type ClientListAction =
  | { type: "saved"; client: RobotClientOut }
  | { type: "refresh" }
  | { type: "loaded"; rows: readonly RobotClientOut[] };

export const EMPTY_LIST: ClientList = { base: null, changes: [], cut: 0 };

export function clientListReducer(state: ClientList, action: ClientListAction): ClientList {
  switch (action.type) {
    case "saved":
      return { ...state, changes: [...state.changes, action.client] };
    case "refresh":
      return { ...state, cut: state.changes.length };
    case "loaded":
      // A row saved while the refresh was on its way may be missing from this list: keep it.
      return { base: action.rows, changes: state.changes.slice(state.cut), cut: 0 };
  }
}

export function clientRows(state: ClientList): RobotClientOut[] {
  return state.changes.reduce(mergeClient, [...(state.base ?? [])]);
}

export type ClientListView =
  | { kind: "loading" }
  | { kind: "error"; error: Error }
  | { kind: "rows"; rows: RobotClientOut[]; refreshError: Error | null; refreshing: boolean };

/**
 * What the page shows. Nothing shown yet: the loading or the full error state. Rows shown: the
 * table stays, with a banner when the refresh failed; a refresh never clears it.
 */
export function clientListView(state: ClientList, load: { error: Error | null; loading: boolean }): ClientListView {
  const rows = clientRows(state);
  if (state.base === null && rows.length === 0) {
    if (load.error) return { kind: "error", error: load.error };
    if (load.loading) return { kind: "loading" };
  }
  return { kind: "rows", rows, refreshError: load.error, refreshing: load.loading };
}
