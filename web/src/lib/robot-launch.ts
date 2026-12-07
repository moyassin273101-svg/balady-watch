"use client";

import { cancelRobotRun } from "./robot";
import { launchWithRobotJs, type RobotJsOutcome } from "./robot-js";
import { startRobotSession } from "./robot-session";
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
