"use client";

import { cancelRobotRun } from "./robot";
import { ROBOT_ANSWER_MS, within } from "./robot-console-state";
import { hasRunningProcess, launchWithRobotJs, stopCurrentProcess, type RobotJsOutcome } from "./robot-js";
import { getRobotSession, startRobotSession, stopRobotSession } from "./robot-session";
import type { RobotRunStarted } from "@/types";

/** i18n key of the Arabic message for a Robot JS launch failure. */
const LAUNCH_ERROR_KEYS: Record<Exclude<RobotJsOutcome, "started">, string> = {
  missing: "robot.launchError.missing",
  processMissing: "robot.launchError.processMissing",
  busy: "robot.launchError.busy",
  failed: "robot.launchError.failed",
};

/** i18n key: the run is cancelled, but the stop of the process this tab started is not confirmed. */
export const CANCEL_STOP_UNSURE = "robot.cancelStopUnsure";

/**
 * Ask Robot JS to stop the process and wait at most ROBOT_ANSWER_MS: with no answer (the
 * consent prompt, a robot that hangs) the stop counts as not taken, so the card never
 * stays waiting for a run the platform has already cancelled.
 */
function stopWithin(processName: string): Promise<boolean> {
  return within(stopCurrentProcess(processName).catch(() => false), ROBOT_ANSWER_MS, false);
}

/** i18n key: this tab is already starting this very run. */
export const ALREADY_STARTING = "robot.launchError.alreadyStarting";

/** Runs Robot JS is starting right now; true once the run was cancelled from this tab meanwhile. */
const launching = new Map<number, boolean>();

/**
 * Act on a started (or re-launched) run. A queued run waits for its turn. A ready run is
 * started on the robot (Robot JS for `uipath`; the server runs `mock` itself), then this
 * tab sends heartbeats. If Robot JS cannot start it, the run is cancelled to free the
 * account. Returns an i18n error key, or null on success.
 *
 * A run cancelled from this tab while Robot JS was still starting it gets no session, and
 * the process that started after all is stopped here (CANCEL_STOP_UNSURE if the robot does
 * not take the stop): a cancelled run never leaves a robot running behind it.
 */
export async function launchStartedRun(started: RobotRunStarted): Promise<string | null> {
  const { run_id: runId, launch } = started;
  if (started.status !== "ready" || !launch) return null;
  if (launch.provider === "uipath") {
    // The same run is already being started here (a second button, a second click): this
    // call changes nothing, so it neither cancels the run nor forgets the first call's mark.
    if (launching.has(runId)) return ALREADY_STARTING;
    launching.set(runId, false);
    const outcome = await launchWithRobotJs(launch).catch((): RobotJsOutcome => "failed");
    const cancelled = launching.get(runId) === true;
    launching.delete(runId);
    if (cancelled) {
      if (outcome !== "started") return null;
      return (await stopWithin(launch.process_name)) ? null : CANCEL_STOP_UNSURE;
    }
    if (outcome !== "started") {
      await cancelRobotRun(runId).catch(() => undefined);
      return LAUNCH_ERROR_KEYS[outcome];
    }
  }
  startRobotSession(runId, launch);
  return null;
}

/**
 * Cancel a run from its card (POST /robot-runs/{id}/cancel accepts a queued, ready or
 * running run). A run this tab launched («تشغيل على جهازي») is held by no robot console,
 * so the platform sends nobody a stop for it: once the cancel is accepted, this tab stops
 * its heartbeats and the UiPath process it started. A run Robot JS is still starting here
 * is marked instead: `launchStartedRun` stops it as soon as the start answers.
 *
 * Returns null when there was no process of this tab to stop now (another tab's or a
 * console's run, a mock run, another run launched here since, a start still waiting, a job
 * that had already ended by itself), true when the robot took the stop, false when it did
 * not or did not answer in ROBOT_ANSWER_MS: the card then asks the user to check the robot
 * PC. A refused cancel throws and stops nothing.
 */
export async function cancelRunFromCard(runId: number): Promise<boolean | null> {
  const before = getRobotSession();
  await cancelRobotRun(runId);
  if (launching.has(runId)) {
    launching.set(runId, true);
    return null;
  }
  // The run's session as it is now: started while the cancel was sent, still there, or ended
  // by itself meanwhile (its heartbeat saw the cancel). Another run's session is not touched.
  const now = getRobotSession();
  const ended = now === null && before?.runId === runId ? before : null;
  const session = now?.runId === runId ? now : ended;
  if (!session) return null;
  if (now === session) stopRobotSession();
  if (session.processName === null || !hasRunningProcess(session.processName)) return null;
  return stopWithin(session.processName);
}
