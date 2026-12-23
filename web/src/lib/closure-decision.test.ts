import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { awaitsClosureDecision, checkDecision, chosenTarget, isClosureDecision, MAX_CANCEL_REASON, takeClosureDecision, transferTargets } from "./closure-decision";
import { taskActionKind } from "./human-tasks";
import { confirmErrorMessage } from "./masar-branch";
import ar from "@/i18n/ar.json";
import type { BranchOut, TaskOut } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

/** The closure decision step, assigned to the licensing manager (renewal v4). */
const DECISION: Pick<TaskOut, "step_type" | "outcomes" | "state" | "check_result"> = {
  step_type: "human", outcomes: ["transfer", "cancel"], state: "assigned", check_result: null,
};

const branch = (id: number, code: string): BranchOut => ({ id, code, name: `فرع تجريبي ${id}`, city: "الرياض", municipality: null, region: null });

describe("isClosureDecision / awaitsClosureDecision", () => {
  it("knows the step by its two outcomes, whatever their order", () => {
    expect(isClosureDecision(DECISION)).toBe(true);
    expect(isClosureDecision({ ...DECISION, outcomes: ["cancel", "transfer"] })).toBe(true);
  });

  it.each([
    ["a plain human step", { ...DECISION, outcomes: null }],
    ["the Masar reply step (a robot's, closure / no_closure)", { ...DECISION, step_type: "robot" as const, outcomes: ["no_closure", "closure"] }],
    ["a human step with other outcomes", { ...DECISION, outcomes: ["transfer", "keep"] }],
    ["one more outcome", { ...DECISION, outcomes: ["transfer", "cancel", "other"] }],
  ])("is not the closure decision: %s", (_label, task) => {
    expect(isClosureDecision(task)).toBe(false);
  });

  it("waits while assigned or escalated, as the API decides (else 409)", () => {
    expect(awaitsClosureDecision(DECISION)).toBe(true);
    expect(awaitsClosureDecision({ ...DECISION, state: "escalated" })).toBe(true);
    for (const state of ["pending", "done", "cancelled", "upcoming"] as const) {
      expect(awaitsClosureDecision({ ...DECISION, state })).toBe(false);
    }
  });

  it("is still a person's open task, so the case page finds it (its «تم» form is hidden)", () => {
    expect(taskActionKind(DECISION)).toBe("complete");
  });
});

describe("transferTargets", () => {
  it("drops the license's current branch; GET /branches already lists only active ones in scope", () => {
    const branches = [branch(1, "RYD-001"), branch(2, "RYD-002"), branch(3, "JED-001")];
    expect(transferTargets(branches, "RYD-001").map((b) => b.code)).toEqual(["RYD-002", "JED-001"]);
    expect(transferTargets([branch(1, "RYD-001")], "RYD-001")).toEqual([]);
  });
});

describe("chosenTarget", () => {
  const before = [branch(2, "RYD-002"), branch(3, "JED-001")];

  it("is the picked branch while the list still offers it", () => {
    expect(chosenTarget(before, 3)?.code).toBe("JED-001");
    expect(chosenTarget(before, null)).toBeNull();
  });

  it("is nothing once a refresh drops the picked branch, so the submit asks for a branch again", () => {
    const after = [branch(2, "RYD-002")];
    const target = chosenTarget(after, 3);
    expect(target).toBeNull();
    expect(checkDecision({ decision: "transfer", targetId: target?.id ?? null })).toEqual({ issue: "closureDecision.errors.target" });
  });
});

describe("checkDecision", () => {
  it("builds a transfer with its target", () => {
    expect(checkDecision({ decision: "transfer", targetId: 7 })).toEqual({ body: { decision: "transfer", target_branch_id: 7 } });
  });

  it("requires a target for a transfer", () => {
    expect(checkDecision({ decision: "transfer", targetId: null })).toEqual({ issue: "closureDecision.errors.target" });
  });

  it("builds a cancel with the trimmed reason", () => {
    expect(checkDecision({ decision: "cancel", reason: "  أُغلق الفرع نهائيًا  " })).toEqual({ body: { decision: "cancel", reason: "أُغلق الفرع نهائيًا" } });
  });

  it.each(["", "   ", "\n"])("requires a reason to cancel (%j)", (reason) => {
    expect(checkDecision({ decision: "cancel", reason })).toEqual({ issue: "closureDecision.errors.reasonRequired" });
  });

  it(`refuses a reason over ${MAX_CANCEL_REASON} characters`, () => {
    expect(checkDecision({ decision: "cancel", reason: "ف".repeat(MAX_CANCEL_REASON) })).toHaveProperty("body");
    expect(checkDecision({ decision: "cancel", reason: "ف".repeat(MAX_CANCEL_REASON + 1) })).toEqual({ issue: "closureDecision.errors.reasonTooLong" });
  });

  it("has an Arabic message for each problem", () => {
    for (const key of ["target", "reasonRequired", "reasonTooLong", "generic"] as const) {
      expect(ar.closureDecision.errors[key]).toMatch(/[؀-ۿ]/);
    }
    expect(ar.closureDecision.cancelWarning).toContain("لا يمكن التراجع");
  });
});

describe("takeClosureDecision", () => {
  it("posts the decision to the task's closure-decision route", async () => {
    fetchMock.mockResolvedValue(json({ id: 61, seq: 3, step_id: 10, step_name: "قرار الإغلاق", step_type: "human", state: "done",
      assignee: null, assigned_at: null, due_at: null, attempts: 0, can_run_robot: false, check_result: null, completed_at: null,
      completed_by: null, evidence_file_id: null, note: null, requires_evidence: false, return_reason: null, robot: null,
      outcome: "transfer", outcomes: ["transfer", "cancel"] }));
    const task = await takeClosureDecision(61, { decision: "transfer", target_branch_id: 7 });
    expect(task.outcome).toBe("transfer");
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/tasks\/61\/closure-decision$/);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ decision: "transfer", target_branch_id: 7 });
  });

  it.each([
    [404, "الفرع المنقول إليه غير موجود"],
    [403, "هذه المهمة ليست لك"],
    [409, "للفرع المنقول إليه ترخيص حالي من النوع نفسه"],
    [409, "الفرع المنقول إليه غير نشط"],
    [409, "هذه المهمة ليست بانتظار قرار الإغلاق"],
    [422, "اختر فرعًا غير فرع الترخيص الحالي"],
  ])("shows the API's Arabic detail on %i (%s)", async (status, detail) => {
    fetchMock.mockResolvedValue(json({ detail }, status));
    const cause = await takeClosureDecision(61, { decision: "cancel", reason: "سبب" }).catch((e: unknown) => e);
    expect(confirmErrorMessage(cause, "generic")).toBe(detail);
  });

  it("falls back to the generic message on a server error", async () => {
    fetchMock.mockResolvedValue(json({ detail: "خطأ" }, 500));
    const cause = await takeClosureDecision(61, { decision: "cancel", reason: "سبب" }).catch((e: unknown) => e);
    expect(confirmErrorMessage(cause, "generic")).toBe("generic");
  });
});
