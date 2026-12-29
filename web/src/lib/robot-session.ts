"use client";

import { abandonRun, sendHeartbeat } from "./robot";
import { ROBOT_ANSWER_MS, within } from "./robot-console-state";
import { runningJobOf, stopCurrentProcess } from "./robot-js";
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
/** The run cancelled elsewhere whose process this tab could not stop (null: none). */
let stopUnsure: number | null = null;
/** Counts the launches from this tab: a stop still in progress for an older run says nothing after a newer one. */
let launches = 0;
/** How many times a cancelled run's process is asked to stop before the tab says it could not. */
export const CANCELLED_STOP_ATTEMPTS = 3;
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
  if (outcome === "cancelled" && session.processName !== null) await stopCancelled(session, session.processName);
}

/**
 * Stop the process of a run the platform cancelled. No more heartbeats will ask again, so a
 * stop the robot refuses or does not answer is sent again after a heartbeat period, a few
 * times. Every attempt is for the job that ran when the cancel was learnt: once that job has
 * ended, a later job of the same process (another run launched here) is never asked to stop.
 * If the job still runs after the last attempt, the tab says so on the run's card
 * (`getStopUnsureRun`), unless another run was launched here since.
 */
async function stopCancelled(session: RobotSession, processName: string): Promise<void> {
  const job = runningJobOf(processName);
  const launchesThen = launches;
  const stillRuns = (): boolean => job !== null && runningJobOf(processName) === job;
  for (let attempt = 1; stillRuns(); attempt += 1) {
    if (await stopProcessWithin(processName)) return;
    if (attempt === CANCELLED_STOP_ATTEMPTS) break;
    await new Promise((done) => setTimeout(done, session.heartbeatSeconds * 1000));
  }
  if (!stillRuns() || launches !== launchesThen) return;
  stopUnsure = session.runId;
  emit();
}

/** Start heartbeats and the pagehide beacon for a launched run (replaces any previous one). */
export function startRobotSession(runId: number, launch: RobotLaunch): void {
  stopRobotSession();
  const heartbeatSeconds = launch.heartbeat_seconds > 0 ? launch.heartbeat_seconds : DEFAULT_HEARTBEAT_SECONDS;
  const processName = launch.provider === "uipath" ? launch.process_name : null;
  const session: RobotSession = { runId, launchToken: launch.launch_token, heartbeatSeconds, processName };
  current = session;
  stopUnsure = null;
  launches += 1;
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

/** The run cancelled elsewhere whose robot this tab could not stop, until the next launch here. */
export function getStopUnsureRun(): number | null {
  return stopUnsure;
}

export function subscribeRobotSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
