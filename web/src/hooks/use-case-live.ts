"use client";

import { useCustom, useTranslate } from "@refinedev/core";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AGENT_STEPS_LIMIT, mergeAgentSteps, parseAgentStep } from "@/lib/agent-steps";
import { openCaseStream, type StreamStatus } from "@/lib/case-stream";
import { coalesce } from "@/lib/coalesce";
import { panelErrorMessage } from "@/lib/panel-state";
import type { AgentStepOut, CaseDetail } from "@/types";

export interface CaseLive {
  /** Agent decisions, newest first: GET /cases/{id}/agent-steps merged with stream events. */
  steps: AgentStepOut[];
  stepsLoading: boolean;
  /** The agent-steps request failed (the API's Arabic message, or a generic one): never "empty". */
  stepsError: string | null;
  /** Ask for the agent steps again (the retry button); `stepsRetrying` while it runs. */
  stepsRetrying: boolean;
  retrySteps: () => void;
  status: StreamStatus;
  /** Arabic message when the stream failed for good (e.g. 404, session ended). */
  error: string | null;
  /** Bumped on every robot_run / robot_step event, so the robot panel refetches. */
  robotVersion: number;
}

const FINAL_STATES: ReadonlySet<string> = new Set(["closed", "cancelled"]);
/** The stream replays the case's history on connect: refetch once per burst, not per event. */
const REFETCH_QUIET_MS = 300;

/**
 * Live view of a case: agent steps from the REST endpoint, then the SSE stream
 * (GET /cases/{id}/events/stream) for new ones. `task` and `case` events call
 * `onCaseChanged` so the page refetches the case. Closed cases do not open the stream.
 */
export function useCaseLive(c: Pick<CaseDetail, "id" | "state">, onCaseChanged: () => void): CaseLive {
  const t = useTranslate();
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
    const caseChanged = coalesce(() => changed.current(), REFETCH_QUIET_MS);
    const robotChanged = coalesce(() => setRobotVersion((v) => v + 1), REFETCH_QUIET_MS);
    const close = openCaseStream(c.id, {
      onStatus: (next, message) => {
        setStatus(next);
        setError(message ?? null);
      },
      onEvent: (event) => {
        if (event.event === "agent_step") {
          const step = parseAgentStep(event.data);
          if (step) setStreamed((prev) => mergeAgentSteps(prev, [step]));
        } else if (event.event === "robot_run" || event.event === "robot_step") {
          robotChanged.call();
        } else if (event.event === "task" || event.event === "case") {
          caseChanged.call();
        }
      },
    });
    return () => {
      close();
      caseChanged.cancel();
      robotChanged.cancel();
    };
  }, [c.id, final]);

  const rest = query.isSuccess ? result.data : null;
  const steps = useMemo(() => mergeAgentSteps(rest ?? [], streamed), [rest, streamed]);
  const { refetch } = query;
  const retrySteps = useCallback((): void => void refetch(), [refetch]);
  const stepsError = query.isError ? panelErrorMessage(query.error, t("agent.loadError")) : null;
  return {
    steps,
    stepsLoading: query.isLoading,
    stepsRetrying: query.isRefetching,
    stepsError,
    retrySteps,
    status: final ? "ended" : status,
    error,
    robotVersion,
  };
}
