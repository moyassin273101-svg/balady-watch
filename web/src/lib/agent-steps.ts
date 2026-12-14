import { apiTime } from "@/lib/datetime";
import { logUnknownEnums } from "@/lib/contract-log";
import { parseTolerant } from "@/lib/enum-tolerance";
import { zAgentStepOut } from "@/schemas/generated/zod.gen";
import type { AgentStepOut } from "@/types";

/** Steps the agent panel keeps (the API pages agent steps by 50 by default). */
export const AGENT_STEPS_LIMIT = 50;

function newestFirst(a: AgentStepOut, b: AgentStepOut): number {
  return (apiTime(b.at) ?? 0) - (apiTime(a.at) ?? 0) || b.id - a.id;
}

/**
 * Merge agent steps by id (later lists win), newest first. Stream events are upserts:
 * a step may arrive twice after a reconnect, or again with its current state.
 */
export function mergeAgentSteps(...lists: AgentStepOut[][]): AgentStepOut[] {
  const byId = new Map<number, AgentStepOut>();
  for (const list of lists) for (const step of list) byId.set(step.id, step);
  return [...byId.values()].sort(newestFirst).slice(0, AGENT_STEPS_LIMIT);
}

/** The agent-steps item carried by an `agent_step` stream event; null if malformed. */
export function parseAgentStep(data: string): AgentStepOut | null {
  try {
    const step = parseTolerant(zAgentStepOut, JSON.parse(data));
    if (!step.success) return null;
    logUnknownEnums("stream agent_step", step.unknown);
    return step.data;
  } catch {
    return null;
  }
}

/** A raw tool key the API did not label (lowercase identifier, e.g. "workflow"). */
const TOOL_KEY = /^[a-z][a-z0-9_]*$/;

/**
 * The Arabic label of an agent step's tool. The API labels the agent's own tools; keys it
 * sends raw (the case engine's "workflow", "approval", "sla") are labelled from
 * ar.json `agent.tools`, and anything else is shown as the API sent it.
 */
export function agentToolLabel(tool: string, t: (key: string, fallback: string) => string): string {
  return TOOL_KEY.test(tool) ? t(`agent.tools.${tool}`, tool) : tool;
}
