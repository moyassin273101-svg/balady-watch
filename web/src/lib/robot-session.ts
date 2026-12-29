"use client";

import { abandonRun, sendHeartbeat } from "./robot";
import { ROBOT_ANSWER_MS, within } from "./robot-console-state";
import { hasRunningProcess, stopCurrentProcess } from "./robot-js";
import type { RobotLaunch } from "@/types";

/** Default heartbeat period when the launch block does not give one (contract: 15 s). */
export const DEFAULT_HEARTBEAT_SECONDS = 15;

export interface RobotSession {
  runId: number;
  launchToken: string;
  heartbeatSeconds: number;
  /** The UiPath process this tab started for the run through Robot JS; null for another provider. */
  processName: string | null;
}

/**
 * The run this tab launched. Module-level (not component state) so heartbeats continue
 * while the user moves between pages; only closing or leaving the tab ends it, through
 * the pagehide beacon. One launched run per tab.
 */
let current: RobotSession | null = null;
let timer: ReturnType<typeof setInterval> | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  for (const listener of listeners) listener();
}

function onPageHide(): void {
  if (current) abandonRun(current.runId, current.launchToken);
}

/**
 * Ask Robot JS to stop the process and wait at most ROBOT_ANSWER_MS: with no answer (the
 * consent prompt, a robot that hangs) the stop counts as not taken. A second request for
 * the same job joins the first (lib/robot-js.ts): the robot is asked once.
 */
export function stopProcessWithin(processName: string): Promise<boolean> {
  return within(stopCurrentProcess(processName).catch(() => false), ROBOT_ANSWER_MS, false);
}

/**
 * One heartbeat. The platform decides: when it says the run is over, this tab stops
 * sending. Only when it says the run was cancelled (maybe from another browser) is the
 * process this tab started for it stopped as well; a run that completed, failed or expired
 * has nothing to stop. A session already ended here (the card's own cancel) is left alone.
 */
async function beat(session: RobotSession): Promise<void> {
  const outcome = await sendHeartbeat(session.runId);
  if (outcome === "ok" || outcome === "error" || current !== session) return;
  stopRobotSession();
  if (outcome !== "cancelled" || session.processName === null) return;
  if (hasRunningProcess(session.processName)) await stopProcessWithin(session.processName);
}

/** Start heartbeats and the pagehide beacon for a launched run (replaces any previous one). */
export function startRobotSession(runId: number, launch: RobotLaunch): void {
  stopRobotSession();
  const heartbeatSeconds = launch.heartbeat_seconds > 0 ? launch.heartbeat_seconds : DEFAULT_HEARTBEAT_SECONDS;
  const processName = launch.provider === "uipath" ? launch.process_name : null;
  const session: RobotSession = { runId, launchToken: launch.launch_token, heartbeatSeconds, processName };
  current = session;
  timer = setInterval(() => void beat(session), heartbeatSeconds * 1000);
  window.addEventListener("pagehide", onPageHide);
  emit();
}

/** Stop heartbeats (run finished, cancelled, or the server said it is no longer active). */
export function stopRobotSession(): void {
  if (timer !== null) clearInterval(timer);
  timer = null;
  if (current && typeof window !== "undefined") window.removeEventListener("pagehide", onPageHide);
  if (current === null) return;
  current = null;
  emit();
}

export function getRobotSession(): RobotSession | null {
  return current;
}

export function subscribeRobotSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
