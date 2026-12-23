import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { buildSteps } from "./case-timeline";
import { riyadhClock, riyadhInstant } from "./datetime";
import { confirmErrorMessage } from "./masar-branch";
import { awaitsMasarReply, canRecordReply, checkReply, isMasarReplyStep, MAX_REPLY_TEXT, recordMasarReply, waitingTone, type ReplyForm } from "./masar-reply";
import ar from "@/i18n/ar.json";
import type { CaseDetail, TaskOut } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const WAITING_AR = "في انتظار إفادة مسار منذ 4 أيام";

/** The reply step while it waits, as GET /cases/{id} returns it (app/services/masar_view.py). */
const REPLY_STEP: TaskOut = {
  id: 52, seq: 2, step_id: 9, step_name: "انتظار إفادة الإخلاء", step_type: "robot", state: "pending",
  assignee: null, assigned_at: null, due_at: null, attempts: 0, can_run_robot: false,
  check_result: null, completed_at: null, completed_by: null, evidence_file_id: null, note: null,
  requires_evidence: false, return_reason: null, robot: null, outcome: null, outcomes: ["no_closure", "closure"],
  waiting_ar: WAITING_AR, waiting_for: null, masar_branch_candidates: null, masar_request_open: true,
};

const MANAGER = ["masar_replies:record", "closure_decisions:decide", "cases:read", "tasks:read"];

describe("the reply step and when it waits (outcomes from the contract, not the text)", () => {
  it("is the robot step whose outcomes are closure / no_closure, in any order", () => {
    expect(isMasarReplyStep(REPLY_STEP)).toBe(true);
    expect(isMasarReplyStep({ ...REPLY_STEP, outcomes: ["closure", "no_closure"] })).toBe(true);
    expect(isMasarReplyStep({ ...REPLY_STEP, outcomes: ["transfer", "cancel"] })).toBe(false);
    expect(isMasarReplyStep({ ...REPLY_STEP, outcomes: ["closure", "no_closure", "other"] })).toBe(false);
  });

  it("waits while escalated even without a waiting text: the API still takes a manual reply", () => {
    const escalated = { ...REPLY_STEP, state: "escalated" as const, waiting_ar: null };
    expect(awaitsMasarReply(escalated)).toBe(true);
    expect(canRecordReply(escalated, MANAGER)).toBe(true);
    expect(canRecordReply(escalated, ["cases:read"])).toBe(false);
  });
});

describe("canRecordReply: only on the step the API marks as waiting, with the permission", () => {
  it("is offered to the licensing manager and to an admin (*:*)", () => {
    expect(canRecordReply(REPLY_STEP, MANAGER)).toBe(true);
    expect(canRecordReply(REPLY_STEP, ["*:*"])).toBe(true);
  });

  it.each([
    ["pending with no waiting text (no request open yet)", { ...REPLY_STEP, waiting_ar: null }, MANAGER],
    ["another robot step with a waiting text", { ...REPLY_STEP, outcomes: null }, MANAGER],
    ["a human step with the same outcomes", { ...REPLY_STEP, step_type: "human" as const }, MANAGER],
    ["the reply step once done", { ...REPLY_STEP, state: "done" as const }, MANAGER],
    ["the reply step while its result is checked", { ...REPLY_STEP, state: "checking" as const }, MANAGER],
    ["the field missing (an older API)", { ...REPLY_STEP, waiting_ar: undefined }, MANAGER],
    ["an upcoming step without an id", { ...REPLY_STEP, id: null }, MANAGER],
    ["a role without masar_replies:record", REPLY_STEP, ["cases:read", "tasks:complete"]],
    ["no permissions loaded", REPLY_STEP, null],
  ])("is not offered for %s", (_label, task, permissions) => {
    expect(canRecordReply(task, permissions)).toBe(false);
  });
});

describe("waitingTone: from the case state, the only signal the API sends", () => {
  it("is escalated when the case is escalated, normal otherwise", () => {
    expect(waitingTone("escalated")).toBe("escalated");
    expect(waitingTone("in_progress")).toBe("normal");
    expect(waitingTone(null)).toBe("normal");
  });
});

describe("the Riyadh time of the reply", () => {
  it("sends the day and time read on a Riyadh clock with +03:00", () => {
    expect(riyadhInstant("2026-12-21", "09:30")).toBe("2026-12-21T09:30:00+03:00");
    expect(riyadhInstant("2026-12-21", "00:00")).toBe("2026-12-21T00:00:00+03:00");
  });

  it.each([["2026-02-30", "10:00"], ["2026-12-21", "24:00"], ["2026-12-21", "10:60"], ["", "10:00"], ["2026-12-21", ""]])(
    "refuses %s %s",
    (day, time) => expect(riyadhInstant(day, time)).toBeNull(),
  );

  it("starts the time field at now on a Riyadh clock, whatever the device's zone", () => {
    // 21:15 UTC is 00:15 the next day in Riyadh.
    expect(riyadhClock(new Date(Date.UTC(2026, 11, 21, 21, 15)))).toBe("00:15");
  });
});

describe("checkReply", () => {
  const NOW = new Date(Date.UTC(2026, 11, 22, 9, 0)); // 12:00 in Riyadh
  const form = (change: Partial<ReplyForm> = {}): ReplyForm => ({ closure: "no", text: "", day: "2026-12-22", time: "11:00", ...change });

  it("builds the body: closure, trimmed text (none → null), the time with its offset", () => {
    expect(checkReply(form({ closure: "yes", text: "  الفرع مغلق  " }), NOW)).toEqual({
      body: { closure: true, reply_text: "الفرع مغلق", replied_at: "2026-12-22T11:00:00+03:00" },
    });
    expect(checkReply(form(), NOW)).toEqual({ body: { closure: false, reply_text: null, replied_at: "2026-12-22T11:00:00+03:00" } });
  });

  it("requires the closure answer", () => {
    expect(checkReply(form({ closure: "" }), NOW)).toEqual({ issues: { closure: "masarReply.errors.closure" } });
  });

  it(`refuses a text over ${MAX_REPLY_TEXT} characters (counted as the API counts them)`, () => {
    expect(checkReply(form({ text: "ف".repeat(MAX_REPLY_TEXT) }), NOW)).toHaveProperty("body");
    expect(checkReply(form({ text: "ف".repeat(MAX_REPLY_TEXT + 1) }), NOW)).toEqual({ issues: { text: "masarReply.errors.textTooLong" } });
  });

  it("refuses a time in the future (Riyadh), and accepts now", () => {
    expect(checkReply(form({ time: "12:01" }), NOW)).toEqual({ issues: { when: "masarReply.errors.future" } });
    expect(checkReply(form({ time: "12:00" }), NOW)).toHaveProperty("body");
  });

  it("refuses a missing or impossible date or time", () => {
    expect(checkReply(form({ day: "" }), NOW)).toEqual({ issues: { when: "masarReply.errors.when" } });
    expect(checkReply(form({ day: "2026-02-30" }), NOW)).toEqual({ issues: { when: "masarReply.errors.when" } });
  });

  it("reports every problem at once", () => {
    const checked = checkReply({ closure: "", text: "ف".repeat(MAX_REPLY_TEXT + 1), day: "", time: "" }, NOW);
    expect(checked).toEqual({ issues: { closure: "masarReply.errors.closure", text: "masarReply.errors.textTooLong", when: "masarReply.errors.when" } });
  });
});

describe("recordMasarReply", () => {
  const BODY = { closure: true, reply_text: null, replied_at: "2026-12-22T11:00:00+03:00" };

  it("posts the reply to the task's masar-reply route", async () => {
    fetchMock.mockResolvedValue(json({ verdict: "recorded", task: { ...REPLY_STEP, state: "done", outcome: "closure", waiting_ar: null } }));
    const result = await recordMasarReply(52, BODY);
    expect(result.verdict).toBe("recorded");
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/tasks\/52\/masar-reply$/);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual(BODY);
  });

  it("returns already_recorded as the API says (the screen shows «سُجّلت هذه الإفادة من قبل»)", async () => {
    fetchMock.mockResolvedValue(json({ verdict: "already_recorded", task: REPLY_STEP }));
    expect((await recordMasarReply(52, BODY)).verdict).toBe("already_recorded");
    expect(ar.masarReply.alreadyRecorded).toContain("سُجّلت هذه الإفادة من قبل");
  });

  it.each([
    [404, "المهمة غير موجودة"],
    [403, "غير مسموح لك بتسجيل إفادة مسار"],
    [409, "هذه المهمة ليست بانتظار إفادة مسار"],
    [422, "وقت الإفادة قبل فتح الطلب أو في المستقبل"],
  ])("shows the API's Arabic detail on %i", async (status, detail) => {
    fetchMock.mockResolvedValue(json({ detail }, status));
    const cause = await recordMasarReply(52, BODY).catch((e: unknown) => e);
    expect(confirmErrorMessage(cause, "generic")).toBe(detail);
  });
});

describe("the case timeline: waiting text and outcomes", () => {
  const c = (timeline: TaskOut[]): Pick<CaseDetail, "timeline" | "current_step"> => ({ timeline, current_step: null });

  it("carries the waiting text of the waiting step", () => {
    expect(buildSteps(c([REPLY_STEP]))[0].waiting).toBe(WAITING_AR);
  });

  it("carries the outcome of a finished step only", () => {
    const done = { ...REPLY_STEP, state: "done" as const, outcome: "closure", waiting_ar: null };
    expect(buildSteps(c([done]))[0]).toMatchObject({ outcome: "closure", waiting: null });
    expect(buildSteps(c([{ ...REPLY_STEP, outcome: "closure" }]))[0].outcome).toBeNull();
  });

  it.each(["closure", "no_closure", "transfer", "cancel"] as const)("names the outcome %s in Arabic", (outcome) => {
    expect(ar.stepOutcomes[outcome]).toMatch(/[؀-ۿ]/);
  });
});
