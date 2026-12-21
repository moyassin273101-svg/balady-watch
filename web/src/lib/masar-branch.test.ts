import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  awaitsMasarBranch,
  checkBranchName,
  confirmErrorMessage,
  confirmMasarBranch,
  MASAR_BRANCH_CODE,
  MAX_MASAR_BRANCH_NAME,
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

/** The task as the API returns it after the robot reported BRANCH_MATCH_UNCERTAIN (handoff.py + masar_results.py). */
const ESCALATED: Pick<TaskOut, "state" | "check_result"> = {
  state: "escalated",
  check_result: { ok: false, reason: "لم يتأكد روبوت مسار من اسم الفرع؛ أكّد اسم الفرع في مسار (المرشّحون: فرع العليا)", handoff: true, confidence: 1, code: MASAR_BRANCH_CODE },
};

const TASK_OUT: TaskOut = {
  id: 41, seq: 2, step_id: 5, step_name: "فتح طلب مسار", step_type: "robot", state: "pending",
  assignee: null, assigned_at: null, due_at: null, attempts: 0, can_run_robot: false,
  check_result: null, completed_at: null, completed_by: null, evidence_file_id: null, note: null,
  requires_evidence: false, return_reason: null, robot: null, outcome: null, outcomes: null,
};

describe("awaitsMasarBranch: only when the API's code says so", () => {
  it("is true for an escalated task whose last escalation is BRANCH_MATCH_UNCERTAIN", () => {
    expect(awaitsMasarBranch(ESCALATED)).toBe(true);
  });

  it.each([
    ["another escalation code (three failures)", { ...ESCALATED, check_result: { ...ESCALATED.check_result, code: "REQUEST_NO_NOT_READ" } }],
    ["a plain hand-off without a code", { ...ESCALATED, check_result: { ok: false, handoff: true, reason: "x" } }],
    ["no check_result", { state: "escalated" as const, check_result: null }],
    ["the code only inside the reason text", { ...ESCALATED, check_result: { handoff: true, reason: `تعذّر: ${MASAR_BRANCH_CODE}` } }],
    ["the code on a task no longer escalated (back with the robot)", { ...ESCALATED, state: "pending" as const }],
    ["the code on an assigned task", { ...ESCALATED, state: "assigned" as const }],
  ])("is false for %s", (_label, task) => {
    expect(awaitsMasarBranch(task)).toBe(false);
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

describe("the dialog", () => {
  const source = readFileSync(fileURLToPath(new URL("../components/tasks/masar-branch-action.tsx", import.meta.url)), "utf8");

  it("has every Arabic text it uses", () => {
    const keys = [...source.matchAll(/t\("(masarBranch\.[a-zA-Z.]+)"/g)].map((m) => m[1]);
    expect(keys.length).toBeGreaterThan(5);
    const section = ar.masarBranch as Record<string, unknown>;
    for (const key of keys) {
      const value = key.split(".").slice(1).reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], section);
      expect(typeof value, key).toBe("string");
    }
  });
});
