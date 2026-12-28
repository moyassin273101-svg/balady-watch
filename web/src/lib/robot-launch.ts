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
 * Cancel a run from its card. A run this tab launched («تشغيل على جهازي») is held by no
 * robot console, so the platform sends nobody a stop for it: once the cancel is accepted,
 * this tab stops the UiPath process it started and its heartbeats. A run another tab or a
 * console started is not this tab's to stop. A stop the robot does not take is not an
 * error here: the confirm dialog tells the user to check the robot PC.
 */
export async function cancelRunFromCard(runId: number): Promise<void> {
  const session = getRobotSession();
  await cancelRobotRun(runId);
  if (session?.runId !== runId) return;
  stopRobotSession();
  if (session.processName !== null) await stopCurrentProcess(session.processName).catch(() => false);
}
