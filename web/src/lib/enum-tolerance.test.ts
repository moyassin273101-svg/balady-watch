import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as z from "zod";

vi.mock("./oidc", () => ({
  getAccessToken: async () => "token",
  renewSilently: async () => null,
  getUserManager: () => null,
}));

import { ApiError, apiFetch, CONTRACT_MESSAGE, INVALID_INPUT_MESSAGE } from "./api";
import { boardStates } from "./case-filters";
import { parseTolerant } from "./enum-tolerance";

const row = z.object({
  id: z.int(),
  status: z.enum(["active", "expired"]),
  kind: z.enum(["a", "b"]).nullish(),
  tags: z.array(z.enum(["x", "y"])).optional(),
  count: z.int().optional().default(0),
  event: z.literal("row").optional(),
});
const list = z.array(row);

describe("parseTolerant", () => {
  it("returns a matching answer unchanged, with nothing unknown", () => {
    expect(parseTolerant(row, { id: 1, status: "active" })).toEqual({
      success: true, data: { id: 1, status: "active", count: 0 }, unknown: [],
    });
  });

  it("keeps an enum value it does not know, as the API sent it", () => {
    const parsed = parseTolerant(list, [{ id: 1, status: "suspended", extra: true }, { id: 2, status: "active" }]);
    expect(parsed).toEqual({
      success: true,
      data: [{ id: 1, status: "suspended", count: 0 }, { id: 2, status: "active", count: 0 }],
      unknown: [{ path: [0, "status"], value: "suspended" }],
    });
  });

  it("keeps unknown values of a nullable enum and inside an array of enums", () => {
    const parsed = parseTolerant(row, { id: 1, status: "active", kind: "c", tags: ["x", "z"] });
    expect(parsed.success && parsed.data).toEqual({ id: 1, status: "active", kind: "c", tags: ["x", "z"], count: 0 });
    expect(parsed.success && parsed.unknown.map((item) => item.value)).toEqual(["c", "z"]);
  });

  it("does not change the input it was given", () => {
    const input = { id: 1, status: "suspended" };
    parseTolerant(row, input);
    expect(input).toEqual({ id: 1, status: "suspended" });
  });

  it.each([
    ["a missing required field", { status: "suspended" }],
    ["a wrongly typed field beside an unknown value", { id: "1", status: "suspended" }],
    ["a number where the enum is", { id: 1, status: 7 }],
    ["null where the enum is required", { id: 1, status: null }],
    ["a missing enum", { id: 1 }],
    ["an empty value", { id: 1, status: "" }],
    ["free text instead of a code", { id: 1, status: "x".repeat(65) }],
    ["an object where the enum is", { id: 1, status: { a: 1 } }],
    ["another value where a literal is", { id: 1, status: "active", event: "other" }],
  ])("stays strict: %s is refused", (_name, input) => {
    expect(parseTolerant(row, input).success).toBe(false);
  });

  it("refuses the whole list when one item has another problem", () => {
    expect(parseTolerant(list, [{ id: 1, status: "suspended" }, { id: 2 }]).success).toBe(false);
  });
});

describe("boardStates", () => {
  it("adds a column for a state the web does not know, after the known ones", () => {
    const states = boardStates([{ state: "open" }, { state: "on_hold" }, { state: "on_hold" }]);
    expect(states.slice(0, 6)).toEqual(["open", "in_progress", "waiting_human", "escalated", "closed", "cancelled"]);
    expect(states.slice(6)).toEqual(["on_hold"]);
  });
});

describe("apiFetch with an enum value the web does not know", () => {
  const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
  const warned = vi.fn();
  const failed = vi.fn();
  const item = {
    id: 1, ref: "CASE-TEST-1", asset_id: 1, asset_kind: "balady", asset_number: null, branch_id: 1, branch_code: "RYD-001",
    branch_name: "فرع تجريبي", region_code: null, closed_at: null, current_step: null, days_left: 20,
    expiry_date: "2027-01-01", opened_at: "2026-12-01T08:00:00", state: "open", template_id: 1, template_kind: "balady",
  };
  const reply = (body: unknown): Response => new Response(JSON.stringify(body), { status: 200 });

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "warn").mockImplementation(warned);
    vi.spyOn(console, "error").mockImplementation(failed);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    fetchMock.mockReset();
    warned.mockReset();
    failed.mockReset();
  });

  it("the plain case fits the contract (the fixture is valid)", async () => {
    fetchMock.mockResolvedValue(reply([item]));
    expect((await apiFetch<unknown[]>("/cases")).data).toHaveLength(1);
    expect(warned).not.toHaveBeenCalled();
  });

  it("returns the answer with the new value and logs it once, not per row or per request", async () => {
    const answer = [{ ...item, state: "under_review" }, { ...item, id: 2, state: "under_review" }];
    fetchMock.mockImplementation(async () => reply(answer));
    const first = await apiFetch<{ state: string }[]>("/cases");
    await apiFetch("/cases?limit=5");
    expect(first.data.map((item) => item.state)).toEqual(["under_review", "under_review"]);
    expect(failed).not.toHaveBeenCalled();
    expect(warned).toHaveBeenCalledTimes(1);
    expect(warned.mock.calls[0]).toEqual([
      "[api-contract] unknown enum value", "GET /cases", { field: "[].state", value: "under_review" },
    ]);
  });

  it("logs a value that does not read like a code as a placeholder", async () => {
    fetchMock.mockResolvedValue(reply([{ ...item, state: "someone@deraah.test" }]));
    await apiFetch("/cases");
    expect(JSON.stringify(warned.mock.calls)).not.toContain("deraah.test");
    expect(warned.mock.calls[0][2]).toEqual({ field: "[].state", value: "{}" });
  });

  it("still refuses a missing field next to a new value", async () => {
    fetchMock.mockResolvedValue(reply([{ ...item, expiry_date: undefined, state: "under_review" }]));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ status: 200, message: CONTRACT_MESSAGE });
  });

  it("does not loosen what the web sends: an unknown enum value in a body is not sent", async () => {
    const error = await apiFetch("/tasks/4/decide", {
      method: "POST", body: JSON.stringify({ decision: "postpone" }), headers: { "Content-Type": "application/json" },
    }).catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe(INVALID_INPUT_MESSAGE);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["a plain object", { decision: "approve" } as unknown as BodyInit],
    ["URLSearchParams", new URLSearchParams({ decision: "approve" })],
    ["a Blob", new Blob(['{"decision":"approve"}'], { type: "application/json" })],
  ])("refuses %s as the body of a JSON route, before sending", async (_name, body) => {
    await expect(apiFetch("/tasks/4/decide", { method: "POST", body })).rejects.toMatchObject({
      status: 422, message: INVALID_INPUT_MESSAGE,
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
