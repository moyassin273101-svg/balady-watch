import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: api.apiFetch }));

import { ApiError } from "./api";
import { setAssetStatus } from "./license-intake";
import { loadStatusPreview, openedCaseHref, previewView } from "./status-preview";
import type { PlannedStep, StatusPreview } from "@/types";

const step = (seq: number, change: Partial<PlannedStep> = {}): PlannedStep => ({ seq, type: "human", label: `خطوة ${seq}`, robot_name: null, human_fallback: false, ...change });
const preview = (change: Partial<StatusPreview> = {}): StatusPreview => ({
  note: "ملاحظة الخادم", opens_case: false, running_case: null, steps: [], template_key: null, template_label: null, ...change,
});

beforeEach(() => vi.resetAllMocks());

describe("what the card shows", () => {
  it("a case opens: its template and its steps in order, robot names and the human fallback kept", () => {
    const steps = [step(2, { type: "robot", label: "تقديم الطلب", robot_name: "روبوت بلدي" }), step(1, { type: "approval" }), step(3, { type: "robot", human_fallback: true })];
    const view = previewView(preview({ opens_case: true, template_key: "balady_suspended", template_label: "رفع إيقاف رخصة بلدي", steps }), "active", "suspended");
    expect(view.opens).toBe("رفع إيقاف رخصة بلدي");
    expect(view.steps.map((s) => [s.seq, s.robot_name, s.human_fallback])).toEqual([[1, null, false], [2, "روبوت بلدي", false], [3, null, true]]);
    expect([view.running, view.note]).toEqual([null, null]);
  });

  it("a case is already running: what happens to it", () => {
    const view = previewView(preview({ running_case: { id: 7, template_label: "تجديد", what_happens: "تُلغى الحالة الجارية" } }), "active", "cancelled");
    expect(view.running).toBe("تُلغى الحالة الجارية");
  });

  it("no case opens: the note", () => {
    expect(previewView(preview(), "active", "cancelled")).toEqual({ opens: null, steps: [], running: null, note: "ملاحظة الخادم" });
  });

  it("the current status again, or «نشط»: the note only, never steps", () => {
    const opens = preview({ opens_case: true, template_label: "حالة", steps: [step(1)], running_case: { id: 7, template_label: "x", what_happens: "y" } });
    expect(previewView(opens, "suspended", "suspended")).toEqual({ opens: null, steps: [], running: null, note: "ملاحظة الخادم" });
    expect(previewView(opens, "suspended", "active")).toEqual({ opens: null, steps: [], running: null, note: "ملاحظة الخادم" });
  });
});

describe("requests", () => {
  it("the preview is asked without a reason, with the status in the query", async () => {
    api.apiFetch.mockResolvedValue({ data: preview(), total: null });
    await loadStatusPreview(3, "suspended");
    expect(api.apiFetch.mock.calls).toEqual([["/assets/3/status-preview?status=suspended"]]);
  });

  it("a failed preview is the panel's error, never the save's", async () => {
    api.apiFetch.mockRejectedValue(new ApiError(500, "خطأ في الخادم"));
    await expect(loadStatusPreview(3, "cancelled")).rejects.toMatchObject({ status: 500 });
  });

  it("after the save: the link to the case it opened, none when it opened none", async () => {
    api.apiFetch.mockResolvedValue({ data: { id: 3, status: "suspended", status_reason: "قرار", opened_case_id: 41 }, total: null });
    expect(openedCaseHref(await setAssetStatus(3, "suspended", "قرار"))).toBe("/cases/41");
    expect([openedCaseHref({ opened_case_id: null }), openedCaseHref({ opened_case_id: undefined })]).toEqual([null, null]);
  });

  it("the server's refusal on save (422) reaches the card as it wrote it", async () => {
    api.apiFetch.mockRejectedValue(new ApiError(422, "السبب مطلوب عند الإيقاف أو الإلغاء"));
    await expect(setAssetStatus(3, "suspended", "قرار")).rejects.toMatchObject({ status: 422, message: "السبب مطلوب عند الإيقاف أو الإلغاء" });
  });
});
