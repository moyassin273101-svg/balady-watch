import { describe, expect, it } from "vitest";

import {
  confidenceTone,
  countActiveCases,
  countInRenewalWindow,
  countOverdueTasks,
  countWaitingOnHumans,
  isInRenewalWindow,
} from "./kpi";

describe("countInRenewalWindow", () => {
  it("counts assets with 90 days or fewer left, including expired ones", () => {
    const assets = [{ days_left: -1 }, { days_left: 0 }, { days_left: 90 }, { days_left: 91 }];
    expect(countInRenewalWindow(assets)).toBe(3);
    expect(isInRenewalWindow({ days_left: 0 })).toBe(true);
    expect(isInRenewalWindow({ days_left: 90 })).toBe(true);
    expect(isInRenewalWindow({ days_left: 91 })).toBe(false);
    expect(isInRenewalWindow({ days_left: -1 })).toBe(true);
  });
});

describe("countActiveCases", () => {
  it("excludes closed and cancelled cases", () => {
    const cases = [
      { state: "open" as const },
      { state: "in_progress" as const },
      { state: "waiting_human" as const },
      { state: "escalated" as const },
      { state: "closed" as const },
      { state: "cancelled" as const },
    ];
    expect(countActiveCases(cases)).toBe(4);
  });
});

describe("countOverdueTasks", () => {
  const now = new Date("2026-12-06T12:00:00Z");

  it("counts assigned/rejected/escalated tasks past their due date only", () => {
    const tasks = [
      { state: "assigned" as const, due_at: "2026-12-06T10:00:00Z" },
      { state: "rejected" as const, due_at: "2026-12-06T13:00:00Z" },
      { state: "escalated" as const, due_at: "2026-12-06T11:00:00Z" },
      { state: "submitted" as const, due_at: "2026-12-05T10:00:00Z" },
      { state: "done" as const, due_at: "2026-12-01T10:00:00Z" },
      { state: "cancelled" as const, due_at: "2026-12-01T10:00:00Z" },
    ];
    expect(countOverdueTasks(tasks, now)).toBe(2);
  });

  it("reads due times without an offset as UTC", () => {
    const tasks = [
      { state: "assigned" as const, due_at: "2026-12-06T11:00:00" },
      { state: "assigned" as const, due_at: "2026-12-06T13:00:00" },
    ];
    expect(countOverdueTasks(tasks, now)).toBe(1);
  });
});

describe("countWaitingOnHumans", () => {
  it("counts assigned, rejected and escalated tasks", () => {
    const tasks = [
      { state: "assigned" as const },
      { state: "rejected" as const },
      { state: "escalated" as const },
      { state: "submitted" as const },
      { state: "checking" as const },
      { state: "done" as const },
    ];
    expect(countWaitingOnHumans(tasks)).toBe(3);
  });
});

describe("confidenceTone", () => {
  it.each([
    [1, "ok"],
    [0.9, "ok"],
    [0.89, "warning"],
    [0.7, "warning"],
    [0.69, "danger"],
    [0, "danger"],
  ] as const)("%f -> %s", (confidence, tone) => {
    expect(confidenceTone(confidence)).toBe(tone);
  });
});
