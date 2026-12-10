import { describe, expect, it } from "vitest";

import { AGENT_STEPS_LIMIT, agentToolLabel, mergeAgentSteps, parseAgentStep } from "./agent-steps";
import { translate } from "@/i18n/provider";
import type { AgentStepOut } from "@/types";

function step(id: number, at: string, summary = `s${id}`): AgentStepOut {
  return { id, at, task_id: null, tool: "t", summary, decision: "info", confidence: 0.9 };
}

describe("mergeAgentSteps", () => {
  it("upserts by id with later lists winning, newest first", () => {
    const rest = [step(2, "2026-12-08T10:00:00Z"), step(1, "2026-12-08T09:00:00Z")];
    const live = [step(2, "2026-12-08T10:00:00Z", "updated"), step(3, "2026-12-08T11:00:00Z")];
    const merged = mergeAgentSteps(rest, live);
    expect(merged.map((s) => s.id)).toEqual([3, 2, 1]);
    expect(merged[1].summary).toBe("updated");
  });

  it("orders late events by time, then by id", () => {
    const merged = mergeAgentSteps([step(5, "2026-12-08T09:00:00Z"), step(4, "2026-12-08T09:00:00Z"), step(6, "2026-12-08T08:00:00Z")]);
    expect(merged.map((s) => s.id)).toEqual([5, 4, 6]);
  });

  it("keeps at most the panel limit", () => {
    const many = Array.from({ length: AGENT_STEPS_LIMIT + 5 }, (_, i) => step(i, new Date(Date.UTC(2026, 0, 1, 0, i)).toISOString()));
    expect(mergeAgentSteps(many)).toHaveLength(AGENT_STEPS_LIMIT);
  });
});

describe("parseAgentStep", () => {
  it("parses an agent-steps item", () => {
    expect(parseAgentStep(JSON.stringify(step(1, "2026-12-08T09:00:00Z")))?.id).toBe(1);
  });

  it.each(["not json", "{}", '{"id":"1","at":"x"}', "null"])("rejects %s", (data) => {
    expect(parseAgentStep(data)).toBeNull();
  });
});

describe("agentToolLabel", () => {
  const t = (key: string, fallback: string) => translate(key, fallback);

  it("labels the engine's raw keys in Arabic, never the word workflow", () => {
    expect(agentToolLabel("workflow", t)).toBe("مسار الحالة");
    expect(agentToolLabel("approval", t)).toBe("قرار الاعتماد");
    expect(agentToolLabel("sla", t)).toBe("مهلة التنفيذ");
  });

  it("keeps labels the API already sent, and unknown keys as they are", () => {
    expect(agentToolLabel("فحص الاعتماديات", t)).toBe("فحص الاعتماديات");
    expect(agentToolLabel("new_tool", t)).toBe("new_tool");
  });
});
