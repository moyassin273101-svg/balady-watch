"use client";

import { cancelRobotRun, relaunchRobotRun } from "./robot";
import { hasRunningProcess, launchWithRobotJs, type RobotJsOutcome } from "./robot-js";
import { getRobotSession, startRobotSession, stopProcessWithin, stopRobotSession } from "./robot-session";
import type { RobotRunStarted } from "@/types";

/** i18n key of the Arabic message for a Robot JS launch failure. */
const LAUNCH_ERROR_KEYS: Record<Exclude<RobotJsOutcome, "started">, string> = {
  missing: "robot.launchError.missing",
  processMissing: "robot.launchError.processMissing",
  busy: "robot.launchError.busy",
  failed: "robot.launchError.failed",
};
/** The same failures when the run could not be cancelled either: the message does not say it was. */
const LAUNCH_ERROR_NOT_CANCELLED_KEYS: typeof LAUNCH_ERROR_KEYS = {
  missing: "robot.launchErrorNotCancelled.missing",
  processMissing: "robot.launchErrorNotCancelled.processMissing",
  busy: "robot.launchErrorNotCancelled.busy",
  failed: "robot.launchErrorNotCancelled.failed",
};

/** i18n key: the run is cancelled, but the stop of the process this tab started is not confirmed. */
export const CANCEL_STOP_UNSURE = "robot.cancelStopUnsure";

/** i18n key: this tab is already starting this very run. */
export const ALREADY_STARTING = "robot.launchError.alreadyStarting";

/** Runs Robot JS is starting right now; true once the run was cancelled from this tab meanwhile. */
const launching = new Map<number, boolean>();
/** Runs this tab is launching again: from before the launch request until the start answered. */
const relaunching = new Set<number>();

/**
 * «تشغيل على جهازي» on a ready run: ask the platform for a fresh launch block, then start
 * it. The request itself replaces the run's tokens, so a second trigger for a run this tab
 * is already launching sends nothing (ALREADY_STARTING): the job being started keeps
 * tokens that still work. Returns an i18n error key, or null; a refused request throws.
 */
export async function launchRunFromCard(runId: number): Promise<string | null> {
  if (relaunching.has(runId) || launching.has(runId)) return ALREADY_STARTING;
  relaunching.add(runId);
  try {
    return await launchStartedRun(await relaunchRobotRun(runId));
  } finally {
    relaunching.delete(runId);
  }
}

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
      // Nothing started, or the job has already ended by itself: no stop and no message.
      if (outcome !== "started" || !hasRunningProcess(launch.process_name)) return null;
      return (await stopProcessWithin(launch.process_name)) ? null : CANCEL_STOP_UNSURE;
    }
    if (outcome !== "started") {
      // The message says the run was cancelled only when the platform accepted the cancel.
      // Any refusal counts as not cancelled, also of a run that was over already: the
      // message then asks the user to look at the card, and never claims a cancel.
      const accepted = await cancelRobotRun(runId).then(
        () => true,
        () => false,
      );
      return (accepted ? LAUNCH_ERROR_KEYS : LAUNCH_ERROR_NOT_CANCELLED_KEYS)[outcome];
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
  return stopProcessWithin(session.processName);
}
