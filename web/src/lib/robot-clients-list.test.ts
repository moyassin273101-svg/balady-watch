import { describe, expect, it } from "vitest";

import { clientListReducer, clientListView, clientRows, EMPTY_LIST, type ClientList, type ClientListAction } from "./robot-clients-list";

import ar from "@/i18n/ar.json";
import { translate } from "@/i18n/provider";
import type { RobotClientOut } from "@/types";

function row(key: string, extra: Partial<RobotClientOut> = {}): RobotClientOut {
  return {
    key, display_name_ar: `روبوت ${key}`, actions: ["masar_open_request"], is_active: true,
    expires_at: "2027-03-21T09:00:00+03:00", created_at: "2026-12-21T09:00:00+03:00",
    rotated_at: null, revoked_at: null, last_used_at: null, ...extra,
  };
}

const run = (...actions: ClientListAction[]): ClientList => actions.reduce(clientListReducer, EMPTY_LIST);
const failed = new Error("تعذّر الاتصال بالخادم.");
const idle = { error: null, loading: false };

describe("the robot tokens list across refreshes", () => {
  it("shows the loading state, then the full error state, while no row was ever shown", () => {
    expect(clientListView(EMPTY_LIST, { error: null, loading: true })).toEqual({ kind: "loading" });
    expect(clientListView(EMPTY_LIST, { error: failed, loading: false })).toEqual({ kind: "error", error: failed });
  });

  it("refresh fails -> the rows already shown stay, with the error banner above them", () => {
    const shown = run({ type: "loaded", rows: [row("a"), row("b")] }, { type: "refresh" });
    // While the refresh is on its way the table stays (no loading state in its place).
    expect(clientListView(shown, { error: null, loading: true })).toMatchObject({ kind: "rows", refreshing: true, refreshError: null });
    const view = clientListView(shown, { error: failed, loading: false });
    expect(view).toEqual({ kind: "rows", rows: [row("a"), row("b")], refreshError: failed, refreshing: false });
  });

  it("refresh fails -> rows saved on the page since the last list stay too", () => {
    const revoked = row("a", { is_active: false, revoked_at: "2026-12-23T10:00:00+03:00" });
    const state = run({ type: "loaded", rows: [row("a"), row("b")] }, { type: "saved", client: row("new") }, { type: "saved", client: revoked }, { type: "refresh" });
    const view = clientListView(state, { error: failed, loading: false });
    expect(view.kind === "rows" && view.rows).toEqual([row("new"), revoked, row("b")]);
  });

  it("a first load that failed still shows a row saved on the page, under the banner", () => {
    const view = clientListView(run({ type: "saved", client: row("new") }), { error: failed, loading: false });
    expect(view).toEqual({ kind: "rows", rows: [row("new")], refreshError: failed, refreshing: false });
  });

  it("a list that arrives replaces the rows and drops the changes it already has", () => {
    const state = run({ type: "loaded", rows: [row("a")] }, { type: "saved", client: row("b") }, { type: "refresh" }, { type: "loaded", rows: [row("b"), row("a")] });
    expect(state.changes).toEqual([]);
    expect(clientListView(state, idle)).toEqual({ kind: "rows", rows: [row("b"), row("a")], refreshError: null, refreshing: false });
  });

  it("keeps a row saved while the refresh was on its way, which that list may lack", () => {
    const state = run({ type: "loaded", rows: [row("a")] }, { type: "refresh" }, { type: "saved", client: row("late") }, { type: "loaded", rows: [row("a")] });
    expect(clientRows(state)).toEqual([row("late"), row("a")]);
  });

  it("an empty list that arrived is rows (the table's empty text), not the loading state", () => {
    expect(clientListView(run({ type: "loaded", rows: [] }), idle)).toEqual({ kind: "rows", rows: [], refreshError: null, refreshing: false });
  });

  it("the banner's Arabic message exists", () => {
    expect(ar.robotClients.refreshFailed).toMatch(/[؀-ۿ]/);
    expect(translate("robotClients.refreshFailed")).toBe(ar.robotClients.refreshFailed);
  });
});
