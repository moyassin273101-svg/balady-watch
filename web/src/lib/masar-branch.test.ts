
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  awaitsMasarBranch,
  branchCandidates,
  checkBranchName,
  confirmErrorMessage,
  confirmMasarBranch,
  MAX_MASAR_BRANCH_NAME,
  scorePercent,
} from "./masar-branch";
import ar from "@/i18n/ar.json";
import { translate } from "@/i18n/provider";
import type { TaskOut } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

/** The task as the API returns it after the robot reported BRANCH_MATCH_UNCERTAIN (app/services/masar_view.py). */
const WAITING: Pick<TaskOut, "waiting_for" | "masar_request_open"> = { waiting_for: "masar_branch", masar_request_open: false };

const TASK_OUT: TaskOut = {
  id: 41, seq: 2, step_id: 5, step_name: "فتح طلب مسار", step_type: "robot", state: "pending",
  assignee: null, assigned_at: null, due_at: null, attempts: 0, can_run_robot: false,
  check_result: null, completed_at: null, completed_by: null, evidence_file_id: null, note: null,
  requires_evidence: false, return_reason: null, robot: null, outcome: null, outcomes: null,
};

describe("awaitsMasarBranch: only when the API's waiting_for says so", () => {
  it("is true while the task waits for the branch name and no Masar request is open", () => {
    expect(awaitsMasarBranch(WAITING)).toBe(true);
    // masar_request_open null: not a Masar step field the API filled; waiting_for still decides.
    expect(awaitsMasarBranch({ waiting_for: "masar_branch", masar_request_open: null })).toBe(true);
  });

  it.each([
    ["waiting for nothing", { waiting_for: null, masar_request_open: false }],
    ["fields missing (an older API)", {}],
    ["a Masar request already open for the case", { waiting_for: "masar_branch" as const, masar_request_open: true }],
  ])("is false for %s", (_label, task) => {
    expect(awaitsMasarBranch(task)).toBe(false);
  });
});

describe("branchCandidates: the robot's candidates as radio options", () => {
  it("orders by score, best first, and shows the score as a percent", () => {
    const task = { masar_branch_candidates: [{ name: "فرع الملز", score: 0.42 }, { name: "فرع العليا", score: 0.873 }] };
    expect(branchCandidates(task).map((c) => c.name)).toEqual(["فرع العليا", "فرع الملز"]);
    expect(branchCandidates(task).map((c) => scorePercent(c.score))).toEqual([87, 42]);
  });

  it("is empty when the API sent none or null", () => {
    expect(branchCandidates({ masar_branch_candidates: [] })).toEqual([]);
    expect(branchCandidates({ masar_branch_candidates: null })).toEqual([]);
  });

  it("keeps a score outside 0..1 inside 0..100", () => {
    expect([scorePercent(-1), scorePercent(1.4)]).toEqual([0, 100]);
  });
});

describe("checkBranchName: 1-200 characters after trimming", () => {
  it.each(["", "   ", "\n\t "])("refuses an empty name (%j)", (raw) => {
    expect(checkBranchName(raw)).toEqual({ error: "masarBranch.errors.required" });
  });

  it("trims and collapses spaces as the API stores the name", () => {
    expect(checkBranchName("  فرع   العليا \n ")).toEqual({ name: "فرع العليا" });
  });

  it("accepts exactly 200 characters and refuses 201", () => {
    expect(checkBranchName("ف".repeat(MAX_MASAR_BRANCH_NAME))).toEqual({ name: "ف".repeat(200) });
    expect(checkBranchName("ف".repeat(201))).toEqual({ error: "masarBranch.errors.tooLong" });
  });

  it("counts characters as the API does, so a character outside the BMP counts once", () => {
    const name = `${"ف".repeat(199)}🏢`;
    expect(name.length).toBe(201); // UTF-16 units
    expect(checkBranchName(name)).toEqual({ name });
    expect(checkBranchName(`${name}ف`)).toEqual({ error: "masarBranch.errors.tooLong" });
  });

  it("counts the length after trimming (200 characters wrapped in spaces pass)", () => {
    expect(checkBranchName(`   ${"ف".repeat(200)}   `)).toEqual({ name: "ف".repeat(200) });
  });

  it("has an Arabic message for each error", () => {
    expect(translate("masarBranch.errors.required")).not.toBe("masarBranch.errors.required");
    expect(translate("masarBranch.errors.tooLong", { max: 200 })).toContain("200");
  });
});

describe("confirmMasarBranch", () => {
  it("posts the trimmed name to the task's masar-branch route and returns the task", async () => {
    fetchMock.mockResolvedValue(json(TASK_OUT));
    const task = await confirmMasarBranch(41, "فرع العليا");
    expect(task.state).toBe("pending");
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/tasks\/41\/masar-branch$/);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ masar_branch_name: "فرع العليا" });
  });

  it.each([
    [404, "المهمة غير موجودة"],
    [403, "هذه المهمة ليست لك"],
    [409, "هذه المهمة ليست بانتظار تأكيد اسم الفرع في مسار"],
    [422, "اكتب اسم الفرع كما يظهر في مسار (حتى 200 حرف)"],
  ])("shows the API's Arabic detail on %i", async (status, detail) => {
    fetchMock.mockResolvedValue(json({ detail }, status));
    const cause = await confirmMasarBranch(41, "فرع").catch((e: unknown) => e);
    expect(confirmErrorMessage(cause, "generic")).toBe(detail);
  });

  it("falls back to the generic message on a server error or a network failure", async () => {
    fetchMock.mockResolvedValue(json({ detail: "خطأ داخلي" }, 500));
    expect(confirmErrorMessage(await confirmMasarBranch(41, "فرع").catch((e: unknown) => e), "generic")).toBe("generic");
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    expect(confirmErrorMessage(await confirmMasarBranch(41, "فرع").catch((e: unknown) => e), "generic")).toBe("generic");
  });
});

describe("the dialog's Arabic texts", () => {
  // The keys masar-branch-action.tsx and checkBranchName use; a missing one would show the raw key.
  const keys = [
    "waiting", "action", "title", "body", "nameLabel", "nameHint", "confirm", "cancel",
    "errors.required", "errors.tooLong", "errors.generic",
  ];

  it.each(keys)("has masarBranch.%s", (key) => {
    const value = key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], ar.masarBranch);
    expect(typeof value).toBe("string");
  });
});
