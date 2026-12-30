"use client";

import { API_BASE, ApiError, apiFetch } from "./api";
import type {
  CaseDetail,
  RobotDiagnostics,
  RobotRunDetail,
  RobotRunStarted,
  RobotRunStatus,
  RobotRunStepOut,
  TaskOut,
} from "@/types";

/** Run states that hold or wait for the portal account (the panel keeps polling them). */
const ACTIVE_STATES: readonly RobotRunStatus[] = ["queued", "ready", "running"];

/** Task states in which a robot step can still be started. */
const OPEN_TASK_STATES: readonly TaskOut["state"][] = ["pending", "assigned", "rejected", "escalated"];

export function isActiveRun(status: RobotRunStatus): boolean {
  return ACTIVE_STATES.includes(status);
}

/** The case's open robot step (the one "تشغيل الروبوت" applies to), if any. */
export function openRobotTask(c: Pick<CaseDetail, "timeline">): TaskOut | null {
  return (
    c.timeline.find(
      (task) => task.step_type === "robot" && task.id !== null && OPEN_TASK_STATES.includes(task.state),
    ) ?? null
  );
}

/** POST /tasks/{id}/robot-run: a run `ready` (with the launch block) or `queued`. */
export async function startRobotRun(taskId: number): Promise<RobotRunStarted> {
  const { data } = await apiFetch<RobotRunStarted>(`/tasks/${taskId}/robot-run`, { method: "POST" });
  return data;
}

/**
 * POST /robot-runs/{id}/launch: the launch block of a `ready` run nobody launched yet. A run
 * already launched (this tab, another one, a robot console) is refused with a 409
 * (`run_already_live`) and keeps its tokens.
 */
export async function relaunchRobotRun(runId: number): Promise<RobotRunStarted> {
  const { data } = await apiFetch<RobotRunStarted>(`/robot-runs/${runId}/launch`, { method: "POST" });
  return data;
}

/** POST /robot-runs/{id}/cancel: cancel a queued, ready or running run and release the account. */
export async function cancelRobotRun(runId: number): Promise<void> {
  await apiFetch<null>(`/robot-runs/${runId}/cancel`, { method: "POST" });
}

/**
 * POST /robot-runs/{id}/heartbeat. "stopped" when the run is no longer active (409) or
 * gone (404): the caller stops sending. "cancelled" when the 409 says why and the reason is
 * `run_cancelled` (maybe from another browser): the caller also stops the robot it started.
 * The other reasons (run_completed, run_failed, run_expired) and a 409 without a code are
 * "stopped". Network and other errors keep the heartbeat going.
 */
export type HeartbeatOutcome = "ok" | "stopped" | "cancelled" | "error";

export async function sendHeartbeat(runId: number): Promise<HeartbeatOutcome> {
  try {
    await apiFetch<null>(`/robot-runs/${runId}/heartbeat`, { method: "POST" });
    return "ok";
  } catch (cause) {
    if (!(cause instanceof ApiError)) return "error";
    if (cause.status === 409 && cause.code === "run_cancelled") return "cancelled";
    if (cause.status === 409 || cause.status === 404) return "stopped";
    return "error";
  }
}

/**
 * Beacon to POST /robot-runs/{id}/abandon on pagehide. A beacon has no Authorization
 * header: the launch token in the body proves the tab. text/plain avoids a CORS preflight.
 */
export function abandonRun(runId: number, launchToken: string): boolean {
  if (typeof navigator === "undefined" || typeof navigator.sendBeacon !== "function") return false;
  const body = new Blob([JSON.stringify({ token: launchToken })], { type: "text/plain" });
  return navigator.sendBeacon(`${API_BASE}/robot-runs/${runId}/abandon`, body);
}

/** GET /cases/{id}/robot-runs: newest first, with steps and screenshot URLs. */
export async function getCaseRobotRuns(caseId: number): Promise<RobotRunDetail[]> {
  const { data } = await apiFetch<RobotRunDetail[]>(`/cases/${caseId}/robot-runs`);
  return data;
}

/** GET /robots/diagnostics: accounts, lock, queue, robots, config and recent failures. */
export async function getRobotDiagnostics(): Promise<RobotDiagnostics> {
  const { data } = await apiFetch<RobotDiagnostics>("/robots/diagnostics");
  return data;
}

/**
 * The label people read for a robot step: its Arabic name, or the contract name if missing.
 * `name_ar` is required by the API contract; accepting it as optional is only a defensive
 * fallback (an empty or absent value must never show a blank step).
 */
export function robotStepLabel(step: Pick<RobotRunStepOut, "name"> & { name_ar?: string | null }): string {
  return step.name_ar?.trim() || step.name;
}
