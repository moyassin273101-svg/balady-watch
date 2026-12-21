import { describe, expect, it } from "vitest";

import ar from "@/i18n/ar.json";
import type { TaskOut } from "@/types";
import { buildSteps, timelineState } from "./case-timeline";

const sara = { id: 7, name: "سارة", email: "s@x.test" };
const nora = { id: 8, name: "نورة", email: "n@x.test" };

function task(over: Partial<TaskOut>): TaskOut {
  return {
    id: 1, seq: 1, step_id: "s1", step_name: "خطوة", step_type: "human", state: "pending",
    assignee: null, assigned_at: null, due_at: null, attempts: 0, can_run_robot: false,
    check_result: null, completed_at: null, completed_by: null, evidence_file_id: null,
    note: null, outcome: null, outcomes: [], requires_evidence: false, return_reason: null, robot: null,
    ...over,
  } as TaskOut;
}

describe("buildSteps: who completed a step", () => {
  it("names the person who finished a done step", () => {
    const [step] = buildSteps({ current_step: null, timeline: [task({ state: "done", assignee: sara, completed_by: nora })] });
    expect(step.completedBy).toBe("نورة");
    expect(step.assignee).toBe("سارة");
  });

  it("is empty when a robot or the system closed the step (completed_by null)", () => {
    const [step] = buildSteps({ current_step: null, timeline: [task({ state: "done", assignee: sara })] });
    expect(step.completedBy).toBeNull();
    expect(step.assignee).toBe("سارة");
  });

  it("is empty for a step that is not done", () => {
    const [step] = buildSteps({ current_step: null, timeline: [task({ state: "rejected", completed_by: nora })] });
    expect(step.completedBy).toBeNull();
  });

  it("has an Arabic label with the name", () => {
    expect(ar.caseDetail.completedBy).toContain("{{name}}");
  });
});

describe("timelineState", () => {
  it("maps the contract states and keeps an unknown one apart", () => {
    expect(timelineState("done")).toBe("done");
    expect(timelineState("cancelled")).toBe("skipped");
    expect(timelineState("pending")).toBe("not_started");
    expect(timelineState("escalated")).toBe("active");
    expect(timelineState("archived" as TaskOut["state"])).toBe("unknown");
  });
});
