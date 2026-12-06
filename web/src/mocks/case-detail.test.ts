import { describe, expect, it } from "vitest";

import type { CaseOut } from "@/types";
import { buildCaseSteps } from "./case-detail";

const BASE: CaseOut = {
  id: 1,
  number: "BW-CASE-000001",
  asset_id: 1,
  asset_kind: "balady",
  asset_number: "44100230",
  branch_code: "RYD-001",
  branch_name: "فرع العليا",
  template_kind: "balady_renewal",
  state: "in_progress",
  current_step_name: "السداد عبر سداد",
  current_step_type: "human",
  assignee_name: "أحمد الزهراني",
  expiry_date: "2026-12-31",
  days_left: 20,
  opened_at: "2026-12-01T00:00:00.000Z",
  closed_at: null,
};

function makeCase(patch: Partial<CaseOut> = {}): CaseOut {
  return { ...BASE, ...patch };
}

describe("buildCaseSteps", () => {
  it("marks steps before the current one done and the next one upcoming", () => {
    const steps = buildCaseSteps(makeCase());
    const currentIdx = steps.findIndex((s) => s.name === "السداد عبر سداد");

    expect(currentIdx).toBeGreaterThan(0);
    expect(steps.slice(0, currentIdx).every((s) => s.state === "done")).toBe(true);
    expect(steps[currentIdx].state).toBe("current");
    expect(steps[currentIdx + 1].state).toBe("upcoming");
    expect(steps.slice(currentIdx + 2).every((s) => s.state === "pending")).toBe(true);
    expect(steps[currentIdx].assignee).toBe("أحمد الزهراني");
  });

  it("marks every step done for a closed case", () => {
    const steps = buildCaseSteps(makeCase({ state: "closed", closed_at: "2026-12-05T00:00:00.000Z" }));
    expect(steps.every((s) => s.state === "done")).toBe(true);
    expect(steps.every((s) => s.at !== null)).toBe(true);
  });

  it("keeps finished steps and skips the rest for a cancelled case", () => {
    const steps = buildCaseSteps(makeCase({ state: "cancelled" }));
    expect(steps.some((s) => s.state === "done")).toBe(true);
    expect(steps.some((s) => s.state === "skipped")).toBe(true);
    expect(steps.some((s) => s.state === "current")).toBe(false);
  });

  it("inserts an unknown current step into the default sequence", () => {
    const steps = buildCaseSteps(makeCase({ current_step_name: "خطوة مخصصة", current_step_type: "human" }));
    const current = steps.find((s) => s.name === "خطوة مخصصة");
    expect(current?.state).toBe("current");
    expect(steps.filter((s) => s.state === "current")).toHaveLength(1);
  });
});
