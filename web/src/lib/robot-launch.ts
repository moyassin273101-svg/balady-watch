"use client";

import { cancelRobotRun } from "./robot";
import { launchWithRobotJs, stopCurrentProcess, type RobotJsOutcome } from "./robot-js";
import { getRobotSession, startRobotSession, stopRobotSession } from "./robot-session";
import type { RobotRunStarted } from "@/types";

/** i18n key of the Arabic message for a Robot JS launch failure. */
const LAUNCH_ERROR_KEYS: Record<Exclude<RobotJsOutcome, "started">, string> = {
  missing: "robot.launchError.missing",
  processMissing: "robot.launchError.processMissing",
  failed: "robot.launchError.failed",
};

/**
 * Act on a started (or re-launched) run. A queued run waits for its turn. A ready run is
 * started on the robot (Robot JS for `uipath`; the server runs `mock` itself), then this
 * tab sends heartbeats. If Robot JS cannot start it, the run is cancelled to free the
 * account. Returns an i18n error key, or null on success.
 */
export async function launchStartedRun(started: RobotRunStarted): Promise<string | null> {
  if (started.status !== "ready" || !started.launch) return null;
  if (started.launch.provider === "uipath") {
    const outcome = await launchWithRobotJs(started.launch);
    if (outcome !== "started") {
      await cancelRobotRun(started.run_id).catch(() => undefined);
      return LAUNCH_ERROR_KEYS[outcome];
    }
  }
  startRobotSession(started.run_id, started.launch);
  return null;
}

/**
 * Cancel a run from its card (POST /robot-runs/{id}/cancel accepts a queued, ready or
 * running run). A run this tab launched («تشغيل على جهازي») is held by no robot console,
 * so the platform sends nobody a stop for it: once the cancel is accepted, this tab stops
 * its heartbeats and the UiPath process it started.
 *
 * Returns null when there was no process of this tab to stop (another tab's or a console's
 * run, a mock run, or another run launched here since), true when the robot took the stop,
 * false when it did not (or the process had ended): the card then asks the user to check
 * the robot PC. A refused cancel throws and stops nothing.
 */
export async function cancelRunFromCard(runId: number): Promise<boolean | null> {
  const session = getRobotSession();
  await cancelRobotRun(runId);
  if (session?.runId !== runId) return null;
  // Meanwhile the session may have ended by itself (its heartbeat saw the cancel) or been
  // replaced by another launch: only this run's own session and process are touched.
  const now = getRobotSession();
  if (now !== null && now !== session) return null;
  if (now === session) stopRobotSession();
  if (session.processName === null) return null;
  return stopCurrentProcess(session.processName).catch(() => false);
}
