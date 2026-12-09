import { apiTime } from "@/lib/datetime";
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
    const step = JSON.parse(data) as AgentStepOut;
    return typeof step?.id === "number" && typeof step.at === "string" ? step : null;
  } catch {
    return null;
  }
}
