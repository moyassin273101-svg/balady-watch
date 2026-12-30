"use client";

import { cancelRobotRun, relaunchRobotRun } from "./robot";
import { launchWithRobotJs, type RobotJsOutcome } from "./robot-js";
import { claimRun, isFollowedElsewhere, releaseRun } from "./robot-previous-session";
import { endSessionOfCancelledRun, followsJobOf, startRobotSession, stopJobOfCancelledRun } from "./robot-session";
import type { RobotLaunch, RobotRunStarted } from "@/types";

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

/** i18n key: this tab is already starting this very run. */
export const ALREADY_STARTING = "robot.launchError.alreadyStarting";
/** i18n key: the job this tab started for this very run still runs. */
export const ALREADY_RUNNING = "robot.launchError.alreadyRunning";
/** i18n key: another tab of this browser started this very run's job, and it still runs. */
export const ALREADY_RUNNING_ELSEWHERE = "robot.launchError.alreadyRunningElsewhere";

/** Runs Robot JS is starting right now. */
const launching = new Set<number>();
/** Runs this tab is launching again: from before the launch request until the start answered. */
const relaunching = new Set<number>();
/**
 * Runs whose cancel from this tab the platform accepted. A cancelled run is never ready
 * again, so a mark is never taken back: a launch block for it that reaches the tab after
 * the cancel's answer (the platform issued it before the cancel) starts nothing. Such a
 * block is seconds late at most, so only the newest CANCELLED_KEPT marks are kept and the
 * set does not grow for as long as the tab lives. The mark of a run whose launch is still
 * on its way here is the one that matters, and is kept whatever its age.
 */
const cancelledHere = new Set<number>();
export const CANCELLED_KEPT = 100;

function markCancelled(runId: number): void {
  cancelledHere.delete(runId); // marked again: it counts as the newest
  cancelledHere.add(runId);
  for (const oldest of cancelledHere) {
    if (cancelledHere.size <= CANCELLED_KEPT) break;
    if (!launching.has(oldest) && !relaunching.has(oldest)) cancelledHere.delete(oldest);
  }
}

/**
 * «تشغيل على جهازي» on a ready run: ask the platform for the run's launch block, then start
 * it. The platform gives it once: a run already launched is refused (409 `run_already_live`)
 * and keeps its tokens. The checks here spare that request and say what this browser knows:
 * a second trigger for a run this tab is already launching sends nothing (ALREADY_STARTING).
 * Returns an i18n error key, or null; a refused request throws and cancels nothing.
 *
 * The platform keeps a run `ready` until its robot's first callback, so the card of a run
 * whose job this tab started can offer the button again once another run has taken the
 * tab's session. Nothing is sent then either (ALREADY_RUNNING). The same card in another tab of the browser
 * is held back the same way (ALREADY_RUNNING_ELSEWHERE): that tab holds the run's lock for
 * as long as it follows the job (lib/robot-previous-session.ts).
 */
export async function launchRunFromCard(runId: number): Promise<string | null> {
  if (relaunching.has(runId) || launching.has(runId)) return ALREADY_STARTING;
  if (followsJobOf(runId)) return ALREADY_RUNNING;
  relaunching.add(runId);
  try {
    if (await isFollowedElsewhere(runId)) return ALREADY_RUNNING_ELSEWHERE;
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
 * A run another tab of the browser follows (it holds the run's lock) is that tab's: nothing
 * is started, and nothing cancelled under its robot (ALREADY_RUNNING_ELSEWHERE).
 *
 * A run this tab has cancelled is never started, also when the cancel came while the run's
 * lock was asked for. One cancelled while Robot JS was still
 * starting it gets no session, and the job that started after all is stopped like any
 * cancelled run's (lib/robot-session.ts): a cancelled run never leaves a robot running
 * behind it.
 */
export async function launchStartedRun(started: RobotRunStarted): Promise<string | null> {
  const { run_id: runId, launch } = started;
  if (started.status !== "ready" || !launch || cancelledHere.has(runId)) return null;
  if (launch.provider === "uipath") {
    // The same run is already being started here (a second button, a second click): this
    // call changes nothing, so it neither cancels the run nor forgets the first call's mark.
    if (launching.has(runId)) return ALREADY_STARTING;
    launching.add(runId);
    try {
      // The run's lock among the browser's tabs, from before the start: kept only while
      // this tab follows a job of the run.
      const claimed = await claimRun(runId);
      if (cancelledHere.has(runId)) return null; // cancelled while the lock was asked for
      if (!claimed) return ALREADY_RUNNING_ELSEWHERE;
      return await startOnRobot(runId, launch);
    } finally {
      launching.delete(runId);
      if (!followsJobOf(runId)) releaseRun(runId);
    }
  }
  startRobotSession(runId, launch);
  return null;
}

/** Start a ready `uipath` run through Robot JS: `launchStartedRun`'s rules. */
async function startOnRobot(runId: number, launch: RobotLaunch): Promise<string | null> {
  const outcome = await launchWithRobotJs(launch).catch((): RobotJsOutcome => "failed");
  launching.delete(runId);
  if (cancelledHere.has(runId)) {
    // Cancelled from this tab meanwhile: no session; what started after all is stopped.
    if (outcome === "started") void stopJobOfCancelledRun(runId, launch);
    return null;
  }
  if (outcome !== "started") {
    // The message says the run was cancelled only when the platform accepted the cancel.
    // Any refusal counts as not cancelled, also of a run that was over already: the
    // message then asks the user to look at the card, and never claims a cancel.
    const accepted = await cancelRobotRun(runId).then(
      () => true,
      () => false,
    );
    // An accepted cancel is the tab's own, whatever asked for it: the run is marked, and
    // what this tab holds for it (a session, a job that runs after all) ends as for the
    // card's cancel. A cancel from here never leaves a robot of the run working.
    if (accepted) afterAcceptedCancel(runId);
    return (accepted ? LAUNCH_ERROR_KEYS : LAUNCH_ERROR_NOT_CANCELLED_KEYS)[outcome];
  }
  startRobotSession(runId, launch);
  return null;
}

/**
 * Cancel a run from its card (POST /robot-runs/{id}/cancel accepts a queued, ready or
 * running run). A run this tab launched («تشغيل على جهازي») is held by no robot console,
 * so the platform sends nobody a stop for it: once the cancel is accepted, this tab stops
 * the job it started for the run through the run's session, which ends when the robot took
 * the stop or the attempts are used up (the card then asks the user to check the robot PC:
 * `getStopUnsureRun`). The card does not wait for that. A run whose launch request or start
 * is still on its way here is only marked: `launchStartedRun` starts nothing for it, or
 * stops what did start. Another run's session and job are never touched, also when that
 * run was launched here and took the tab's session, before the cancel or while it was sent:
 * the cancelled run's job is found by run id and still stopped.
 * A refused cancel throws and stops nothing.
 */
export async function cancelRunFromCard(runId: number): Promise<void> {
  await cancelRobotRun(runId);
  afterAcceptedCancel(runId);
}

function afterAcceptedCancel(runId: number): void {
  markCancelled(runId);
  void endSessionOfCancelledRun(runId);
}
