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
const idle = { loading: false };
const busy = { loading: true };

describe("the robot tokens list across refreshes", () => {
  it("shows the loading state, then the full error state, while no row was ever shown", () => {
    expect(clientListView(EMPTY_LIST, busy)).toEqual({ kind: "loading" });
    const failedFirst = run({ type: "failed", error: failed });
    expect(clientListView(failedFirst, idle)).toEqual({ kind: "error", error: failed });
    // Its retry shows the loading state again.
    expect(clientListView(run({ type: "failed", error: failed }, { type: "refresh" }), busy)).toEqual({ kind: "loading" });
  });

  it("refresh fails -> the rows already shown stay, with the error banner above them", () => {
    const shown = run({ type: "loaded", rows: [row("a"), row("b")] }, { type: "refresh" });
    // While the refresh is on its way the table stays (no loading state in its place).
    expect(clientListView(shown, busy)).toMatchObject({ kind: "rows", refreshing: true, refreshError: null });
    const view = clientListView(clientListReducer(shown, { type: "failed", error: failed }), idle);
    expect(view).toEqual({ kind: "rows", rows: [row("a"), row("b")], refreshError: failed, refreshing: false, onlySaved: false });
  });

  it("the banner stays while its own retry runs, and goes when a list arrives", () => {
    const failedOnce = run({ type: "loaded", rows: [row("a")] }, { type: "refresh" }, { type: "failed", error: failed }, { type: "refresh" });
    expect(clientListView(failedOnce, busy)).toMatchObject({ kind: "rows", refreshError: failed, refreshing: true });
    const back = clientListReducer(failedOnce, { type: "loaded", rows: [row("a")] });
    expect(clientListView(back, idle)).toMatchObject({ kind: "rows", refreshError: null, refreshing: false });
  });

  it("refresh fails -> rows saved on the page since the last list stay too", () => {
    const revoked = row("a", { is_active: false, revoked_at: "2026-12-23T10:00:00+03:00" });
    const state = run(
      { type: "loaded", rows: [row("a"), row("b")] }, { type: "saved", client: row("new") }, { type: "saved", client: revoked },
      { type: "refresh" }, { type: "failed", error: failed },
    );
    const view = clientListView(state, idle);
    expect(view.kind === "rows" && view.rows).toEqual([row("new"), revoked, row("b")]);
  });

  it("a first load that failed still shows a row saved on the page, marked as the only rows known", () => {
    const view = clientListView(run({ type: "failed", error: failed }, { type: "saved", client: row("new") }), idle);
    expect(view).toEqual({ kind: "rows", rows: [row("new")], refreshError: failed, refreshing: false, onlySaved: true });
  });

  it("a list that arrives replaces the rows and drops the changes it already has", () => {
    const state = run({ type: "loaded", rows: [row("a")] }, { type: "saved", client: row("b") }, { type: "refresh" }, { type: "loaded", rows: [row("b"), row("a")] });
    expect(state.changes).toEqual([]);
    expect(clientListView(state, idle)).toEqual({ kind: "rows", rows: [row("b"), row("a")], refreshError: null, refreshing: false, onlySaved: false });
  });

  it("keeps a row saved while the refresh was on its way, which that list may lack", () => {
    const state = run({ type: "loaded", rows: [row("a")] }, { type: "refresh" }, { type: "saved", client: row("late") }, { type: "loaded", rows: [row("a")] });
    expect(clientRows(state)).toEqual([row("late"), row("a")]);
  });

  it("an empty list that arrived is rows (the table's empty text), not the loading state", () => {
    expect(clientListView(run({ type: "loaded", rows: [] }), idle)).toEqual({ kind: "rows", rows: [], refreshError: null, refreshing: false, onlySaved: false });
  });

  it("the banners' Arabic messages exist; the one without a list claims no earlier load", () => {
    for (const key of ["refreshFailed", "loadFailedSavedOnly"] as const) {
      expect(ar.robotClients[key]).toMatch(/[؀-ۿ]/);
      expect(translate(`robotClients.${key}`)).toBe(ar.robotClients[key]);
    }
    expect(ar.robotClients.loadFailedSavedOnly).not.toContain("آخر تحميل ناجح");
  });
});
