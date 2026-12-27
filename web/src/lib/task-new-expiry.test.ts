import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch } from "./api";
import { completeTask } from "./human-tasks";
import { firstNewExpiryDay, LICENSE_STAGE_NO, needsNewExpiry, newExpiryIssue } from "./task-new-expiry";

vi.mock("./oidc", () => ({ getAccessToken: vi.fn(), renewSilently: vi.fn(), getUserManager: () => null }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: vi.fn() }));
const fetchMock = vi.mocked(apiFetch);

const TODAY = "2026-12-27";

describe("needsNewExpiry", () => {
  const handoff = { handoff: true, reason: "فشل الروبوت" };

  it("is the handed-off step of the license stage only", () => {
    expect(needsNewExpiry({ check_result: handoff, stage_no: LICENSE_STAGE_NO })).toBe(true);
    expect(needsNewExpiry({ check_result: handoff, stage_no: 10 })).toBe(false);
    expect(needsNewExpiry({ check_result: null, stage_no: LICENSE_STAGE_NO })).toBe(false);
  });

  it("is never a v3 / v4 step (no stage): the API refuses the date there", () => {
    expect(needsNewExpiry({ check_result: handoff, stage_no: null })).toBe(false);
    expect(needsNewExpiry({ check_result: handoff })).toBe(false);
  });
});

describe("newExpiryIssue", () => {
  it("asks for the date", () => {
    expect(newExpiryIssue("", TODAY)).toBe("tasks.newExpiryRequired");
    expect(newExpiryIssue("  ", TODAY)).toBe("tasks.newExpiryRequired");
  });

  it("refuses what is not a calendar day", () => {
    for (const bad of ["27/12/2027", "2027-02-30", "2027-13-01", "1449-06-21T00:00", "next year"]) {
      expect(newExpiryIssue(bad, TODAY)).toBe("tasks.newExpiryInvalid");
    }
  });

  it("refuses today and the past, as the API does, and accepts the next day", () => {
    expect(newExpiryIssue(TODAY, TODAY)).toBe("tasks.newExpiryPast");
    expect(newExpiryIssue("2026-12-26", TODAY)).toBe("tasks.newExpiryPast");
    expect(newExpiryIssue("2026-12-28", TODAY)).toBeNull();
    expect(newExpiryIssue("2027-12-27", TODAY)).toBeNull();
    expect(firstNewExpiryDay(TODAY)).toBe("2026-12-28");
    expect(firstNewExpiryDay("2026-12-31")).toBe("2027-01-01");
  });
});

describe("completeTask with the new expiry date", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockResolvedValue({ data: {}, total: null });
  });

  const body = (): unknown => JSON.parse(String(fetchMock.mock.calls[0][1]?.body));

  it("sends new_expiry_date with the note and the evidence", async () => {
    await completeTask(4, " نزّلتها بنفسي ", 11, "2027-12-27");
    expect(fetchMock.mock.calls[0][0]).toBe("/tasks/4/complete");
    expect(body()).toEqual({ note: "نزّلتها بنفسي", evidence_file_id: 11, new_expiry_date: "2027-12-27" });
  });

  it("leaves the field out when there is no date (the API answers 422 to it on other tasks)", async () => {
    await completeTask(4, "تم", null);
    expect(body()).toEqual({ note: "تم", evidence_file_id: null });
    fetchMock.mockClear();
    await completeTask(4, "تم", null, null);
    expect(body()).not.toHaveProperty("new_expiry_date");
  });
});
