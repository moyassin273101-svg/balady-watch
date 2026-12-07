"use client";

import { useCustom } from "@refinedev/core";
import { useEffect, useMemo, useRef, useState } from "react";

import { AGENT_STEPS_LIMIT, mergeAgentSteps, parseAgentStep } from "@/lib/agent-steps";
import { openCaseStream, type StreamStatus } from "@/lib/case-stream";
import type { AgentStepOut, CaseDetail } from "@/types";

export interface CaseLive {
  /** Agent decisions, newest first: GET /cases/{id}/agent-steps merged with stream events. */
  steps: AgentStepOut[];
  stepsLoading: boolean;
  status: StreamStatus;
  /** Arabic message when the stream failed for good (e.g. 404, session ended). */
  error: string | null;
  /** Bumped on every robot_run / robot_step event, so the robot panel refetches. */
  robotVersion: number;
}

const FINAL_STATES: ReadonlySet<string> = new Set(["closed", "cancelled"]);

/**
 * Live view of a case: agent steps from the REST endpoint, then the SSE stream
 * (GET /cases/{id}/events/stream) for new ones. `task` and `case` events call
 * `onCaseChanged` so the page refetches the case. Closed cases do not open the stream.
 */
export function useCaseLive(c: Pick<CaseDetail, "id" | "state">, onCaseChanged: () => void): CaseLive {
  const final = FINAL_STATES.has(c.state);
  const { result, query } = useCustom<AgentStepOut[]>({
    url: `/cases/${c.id}/agent-steps?limit=${AGENT_STEPS_LIMIT}`,
    method: "get",
  });
  const [streamed, setStreamed] = useState<AgentStepOut[]>([]);
  const [status, setStatus] = useState<StreamStatus>(final ? "ended" : "connecting");
  const [error, setError] = useState<string | null>(null);
  const [robotVersion, setRobotVersion] = useState(0);
  const changed = useRef(onCaseChanged);
  useEffect(() => {
    changed.current = onCaseChanged;
  }, [onCaseChanged]);

  useEffect(() => {
    if (final) return;
    return openCaseStream(c.id, {
      onStatus: (next, message) => {
        setStatus(next);
        setError(message ?? null);
      },
      onEvent: (event) => {
        if (event.event === "agent_step") {
          const step = parseAgentStep(event.data);
          if (step) setStreamed((prev) => mergeAgentSteps(prev, [step]));
        } else if (event.event === "robot_run" || event.event === "robot_step") {
          setRobotVersion((v) => v + 1);
        } else if (event.event === "task" || event.event === "case") {
          changed.current();
        }
      },
    });
  }, [c.id, final]);

  const rest = query.isSuccess ? result.data : null;
  const steps = useMemo(() => mergeAgentSteps(rest ?? [], streamed), [rest, streamed]);
  return { steps, stepsLoading: query.isLoading, status: final ? "ended" : status, error, robotVersion };
}
