import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch } from "./api";
import {
  blockReason,
  completeTask,
  decideTask,
  isMyTask,
  linkErrorKey,
  myOpenTask,
  resolveTaskLink,
  slaStage,
  taskActionKind,
  taskHref,
  uploadEvidence,
} from "./human-tasks";
import type { TaskOut } from "@/types";

vi.mock("./api", () => ({ apiFetch: vi.fn() }));
const fetchMock = vi.mocked(apiFetch);

function task(overrides: Partial<TaskOut>): TaskOut {
  return {
    id: 1, seq: 1, step_id: 1, step_name: "رفع الإيصال", step_type: "human", state: "assigned",
    assignee: { id: 7, name: "سارة", email: "s@x.test" }, assigned_at: null, due_at: null,
    attempts: 0, can_run_robot: false, check_result: null, completed_at: null, completed_by: null,
    evidence_file_id: null, note: null, requires_evidence: false, return_reason: null, robot: null,
    ...overrides,
  };
}

const me = { id: 7, permissions: [] as string[] };

describe("taskActionKind", () => {
  it.each([
    ["human", "assigned", null, "complete"],
    ["human", "rejected", null, "complete"],
    ["human", "escalated", null, "complete"],
    ["human", "submitted", null, null],
    ["human", "done", null, null],
    ["approval", "assigned", null, "decide"],
    ["approval", "escalated", null, "decide"],
    ["approval", "rejected", null, null],
    ["robot", "assigned", null, null],
    ["agent_check", "assigned", { ok: false, handoff: true }, "handoff"],
    ["robot", "escalated", { ok: false, handoff: true }, "handoff"],
    ["approval", "escalated", { ok: false, handoff: true }, "handoff"],
    ["agent_check", "checking", { ok: false, handoff: true }, null],
    ["agent_check", "assigned", { ok: false }, null],
  ] as const)("%s in %s (%o) -> %s", (step_type, state, check_result, expected) => {
    expect(taskActionKind(task({ step_type, state, check_result }))).toBe(expected);
  });
});

describe("isMyTask / myOpenTask", () => {
  it("is the assignee's task", () => {
    expect(isMyTask(task({}), me)).toBe(true);
    expect(isMyTask(task({ assignee: { id: 9, name: "x", email: "x@x.test" } }), me)).toBe(false);
  });

  it("lets a holder of tasks:complete_escalated act on an escalated task only", () => {
    const manager = { id: 1, permissions: ["tasks:complete_escalated"] };
    expect(isMyTask(task({ state: "escalated" }), manager)).toBe(true);
    expect(isMyTask(task({ state: "assigned" }), manager)).toBe(false);
  });

  it("picks the first actionable task of the user, skipping upcoming steps", () => {
    const timeline = [
      task({ id: 1, state: "done" }),
      task({ id: null, state: "upcoming" }),
      task({ id: 3, step_type: "approval", state: "assigned" }),
    ];
    expect(myOpenTask(timeline, me)?.id).toBe(3);
    expect(myOpenTask(timeline.slice(0, 2), me)).toBeNull();
  });
});

describe("blockReason", () => {
  const base = { kind: "complete" as const, requiresEvidence: false, hasEvidence: false, note: "" };

  it("needs evidence when the step requires it", () => {
    expect(blockReason({ ...base, requiresEvidence: true })).toBe("tasks.evidenceFirst");
    expect(blockReason({ ...base, requiresEvidence: true, hasEvidence: true })).toBeNull();
    expect(blockReason(base)).toBeNull();
  });

  it("needs a reason to close a hand-off", () => {
    expect(blockReason({ ...base, kind: "handoff", note: "  " })).toBe("tasks.handoffReasonRequired");
    expect(blockReason({ ...base, kind: "handoff", note: "مطابق" })).toBeNull();
    expect(blockReason({ ...base, kind: "handoff", note: "مطابق", requiresEvidence: true })).toBe("tasks.evidenceFirst");
  });

  it("needs a reason to reject, not to approve", () => {
    const decide = { ...base, kind: "decide" as const, requiresEvidence: true };
    expect(blockReason(decide, "approve")).toBeNull();
    expect(blockReason(decide, "reject")).toBe("tasks.rejectReasonRequired");
    expect(blockReason({ ...decide, note: "المبلغ خاطئ" }, "reject")).toBeNull();
  });

  it("refuses a note longer than the API limit", () => {
    expect(blockReason({ ...base, note: "x".repeat(2001) })).toBe("tasks.noteTooLong");
  });
});

describe("slaStage", () => {
  it.each([
    [null, 0], [0, 0], [0.49, 0], [0.5, 1], [0.99, 1], [1, 2], [1.49, 2], [1.5, 3], [4, 3],
  ] as const)("ratio %s -> stage %s", (ratio, stage) => {
    expect(slaStage(ratio)).toBe(stage);
  });
});

describe("task links", () => {
  beforeEach(() => fetchMock.mockReset());

  it("maps refused links to clear messages", () => {
    expect(linkErrorKey(403)).toBe("taskLink.forbidden");
    expect(linkErrorKey(404)).toBe("taskLink.notFound");
    expect(linkErrorKey(410)).toBe("taskLink.expired");
    expect(linkErrorKey(500)).toBe("taskLink.failed");
  });

  it("resolves a token once even when called twice", async () => {
    fetchMock.mockResolvedValue({ data: { task_id: 5, case_id: 2 }, total: null });
    const [a, b] = await Promise.all([resolveTaskLink("tok-1"), resolveTaskLink("tok-1")]);
    expect(a).toEqual({ task_id: 5, case_id: 2 });
    expect(b).toBe(a);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/task-links/resolve");
    expect(JSON.parse(String(init?.body))).toEqual({ token: "tok-1" });
    expect(taskHref(a)).toBe("/cases/2#task-5");
  });
});

describe("task API calls", () => {
  beforeEach(() => fetchMock.mockReset());

  it("completes with a trimmed note and the evidence id", async () => {
    fetchMock.mockResolvedValue({ data: task({ state: "submitted" }), total: null });
    await completeTask(4, "  تم الدفع ", 11);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/tasks/4/complete");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ note: "تم الدفع", evidence_file_id: 11 });
  });

  it("sends an empty note as null", async () => {
    fetchMock.mockResolvedValue({ data: task({}), total: null });
    await completeTask(4, "   ", null);
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({ note: null, evidence_file_id: null });
  });

  it("decides approve / reject", async () => {
    fetchMock.mockResolvedValue({ data: task({}), total: null });
    await decideTask(8, "reject", "ناقص التوقيع");
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/tasks/8/decide");
    expect(JSON.parse(String(init?.body))).toEqual({ decision: "reject", note: "ناقص التوقيع" });
  });

  it("uploads evidence as multipart with the case id", async () => {
    fetchMock.mockResolvedValue({ data: { id: 12 }, total: null });
    const file = new File(["%PDF"], "receipt.pdf", { type: "application/pdf" });
    const doc = await uploadEvidence(3, file);
    expect(doc.id).toBe(12);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/documents");
    const form = init?.body as FormData;
    expect(form.get("case_id")).toBe("3");
    expect(form.get("kind")).toBe("evidence");
    expect((form.get("file") as File).name).toBe("receipt.pdf");
  });
});
