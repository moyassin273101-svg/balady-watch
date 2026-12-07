import { describe, expect, it } from "vitest";

import { slaProgress, toneFromDaysLeft, toneFromSla, worstTone, taskTone } from "./status";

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

describe("toneFromSla", () => {
  it.each([
    [0, "ok"],
    [0.49, "ok"],
    [0.5, "warning"],
    [0.99, "warning"],
    [1, "escalated"],
    [1.49, "escalated"],
    [1.5, "danger"],
    [3, "danger"],
  ] as const)("%f of SLA -> %s", (progress, tone) => {
    expect(toneFromSla(progress)).toBe(tone);
  });
});

describe("slaProgress", () => {
  const opened = "2026-12-01T00:00:00Z";
  const due = "2026-12-03T00:00:00Z";

  it("is the used fraction of the SLA", () => {
    expect(slaProgress(opened, due, new Date("2026-12-02T00:00:00Z"))).toBe(0.5);
    expect(slaProgress(opened, due, new Date("2026-12-04T00:00:00Z"))).toBe(1.5);
  });

  it("handles a zero-length SLA", () => {
    expect(slaProgress(due, due, new Date("2026-12-02T00:00:00Z"))).toBe(0);
    expect(slaProgress(due, due, new Date("2026-12-03T00:00:00Z"))).toBe(Number.POSITIVE_INFINITY);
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
    [0.6, 200, "warning"],
    [1.2, 200, "escalated"],
    [1.6, 200, "danger"],
    [0.1, 5, "danger"],
    [1.2, 60, "escalated"],
  ] as const)("sla_ratio=%s days_left=%s -> %s", (sla_ratio, days_left, expected) => {
    expect(taskTone({ sla_ratio, days_left })).toBe(expected);
  });
});
