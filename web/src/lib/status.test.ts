import { describe, expect, it } from "vitest";

import { slaStageBadge, taskTone, toneFromDaysLeft, toneFromSlaStage, worstTone } from "./status";

describe("toneFromDaysLeft", () => {
  it.each([
    [-3, "danger"],
    [0, "danger"],
    [7, "danger"],
    [8, "escalated"],
    [30, "escalated"],
    [31, "warning"],
    [60, "warning"],
    [90, "warning"],
    [91, "ok"],
  ] as const)("%i days -> %s", (days, tone) => {
    expect(toneFromDaysLeft(days)).toBe(tone);
  });
});

describe("SLA stage from the API", () => {
  it.each([
    [null, "ok"],
    [0, "ok"],
    [1, "warning"],
    [2, "escalated"],
    [3, "danger"],
  ] as const)("sla_stage=%s -> %s", (stage, tone) => {
    expect(toneFromSlaStage(stage)).toBe(tone);
  });

  it("shows a badge for stages 1 to 3 only", () => {
    expect(slaStageBadge(null)).toBeNull();
    expect(slaStageBadge(0)).toBeNull();
    expect(slaStageBadge(1)).toEqual({ tone: "warning", key: "tasks.slaStage1" });
    expect(slaStageBadge(2)).toEqual({ tone: "escalated", key: "tasks.slaStage2" });
    expect(slaStageBadge(3)).toEqual({ tone: "danger", key: "tasks.slaStage3" });
  });
});

describe("worstTone", () => {
  it("returns the most severe tone", () => {
    expect(worstTone("ok", "escalated", "warning")).toBe("escalated");
    expect(worstTone()).toBe("ok");
  });
});

describe("taskTone", () => {
  it.each([
    [null, 200, "ok"],
    [0, 200, "ok"],
    [1, 200, "warning"],
    [2, 200, "escalated"],
    [3, 200, "danger"],
    [0, 5, "danger"],
    [2, 60, "escalated"],
  ] as const)("sla_stage=%s days_left=%s -> %s", (sla_stage, days_left, expected) => {
    expect(taskTone({ sla_stage, days_left })).toBe(expected);
  });

  it("takes the SLA color from sla_stage only, never from sla_ratio", () => {
    // A ratio past every limit with stage 0, and a ratio of 0 with stage 3: the stage wins.
    const late = { sla_ratio: 9, sla_stage: 0, days_left: 200 };
    const fresh = { sla_ratio: 0, sla_stage: 3, days_left: 200 };
    const noSla = { sla_ratio: 2, sla_stage: null, days_left: 200 };
    expect(taskTone(late)).toBe("ok");
    expect(taskTone(fresh)).toBe("danger");
    expect(taskTone(noSla)).toBe("ok");
    expect(slaStageBadge(late.sla_stage)).toBeNull();
    expect(slaStageBadge(fresh.sla_stage)?.tone).toBe("danger");
  });
});
