"use client";

import { abandonRun, isActiveRun, sendHeartbeat } from "./robot";
import { ROBOT_ANSWER_MS, within } from "./robot-console-state";
import { runningJobOf, stopCurrentProcess, subscribeRobotJobs } from "./robot-js";
import { forgetLaunchedJob, rememberLaunchedJob } from "./robot-previous-session";
import type { RobotLaunch, RobotRunDetail } from "@/types";

/** Default heartbeat period when the launch block does not give one (contract: 15 s). */
export const DEFAULT_HEARTBEAT_SECONDS = 15;

export interface RobotSession {
  runId: number;
  launchToken: string;
  heartbeatSeconds: number;
  /** The UiPath process this tab started for the run through Robot JS; null for another provider. */
  processName: string | null;
  /** That process's job as it ran when the session started (lib/robot-js.ts `runningJobOf`); null: none. */
  job: object | null;
}

/**
 * The run this tab launched. Module-level (not component state) so heartbeats continue
 * while the user moves between pages; only closing or leaving the tab ends it, through
 * the pagehide beacon. One launched run per tab.
 */
let current: RobotSession | null = null;
let timer: ReturnType<typeof setInterval> | null = null;
/** The session of the cancelled run whose job this tab could not stop (null: none). */
let stopUnsure: RobotSession | null = null;
/** The session kept alive while its cancelled run's job is asked to stop, with that work (null: none). */
let ending: { session: RobotSession; done: Promise<void> } | null = null;
/**
 * The session of every run this tab started a job for, by run id, kept while that job runs:
 * a cancel accepted later finds the run's job whichever run holds the tab's session by then.
 * An entry goes as soon as its job ended (`dropEndedJobs`): there is nothing left to stop.
 * The browser keeps a record of the same jobs for the page that loads after this one
 * (lib/robot-previous-session.ts).
 */
const jobSessions = new Map<number, RobotSession>();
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
 * Ask Robot JS to stop the session's process and wait at most ROBOT_ANSWER_MS: with no
 * answer (the consent prompt, a robot that hangs) the stop counts as not taken. A second
 * request for the same job joins the first (lib/robot-js.ts): the robot is asked once.
 * Called only while the session's own job runs (`runsStill`), in the same task.
 */
function stopJobWithin(processName: string): Promise<boolean> {
  return within(stopCurrentProcess(processName).catch(() => false), ROBOT_ANSWER_MS, false);
}

/**
 * One heartbeat. The platform decides: when it says the run is over, the session ends.
 * Only when it says the run was cancelled (maybe from another browser) is the process this
 * tab started for it stopped as well; a run that completed, failed or expired has nothing
 * to stop. A session already ended here is left alone.
 */
async function beat(session: RobotSession): Promise<void> {
  const outcome = await sendHeartbeat(session.runId);
  if (outcome === "ok" || outcome === "error") return;
  await finishSession(session, outcome === "cancelled");
}

/**
 * The platform says the session's run is over: the one way a session ends for that reason,
 * whoever learnt it first (the heartbeat, the case page's run list, the card's own cancel).
 * A cancelled run whose job still runs keeps its session, heartbeats included, until the
 * robot took the stop, the job ended, or the attempts are used up (`stopCancelled`); only
 * then does the session end. Whoever learns of the cancel meanwhile joins that same work:
 * one stop, never two.
 */
function finishSession(session: RobotSession, cancelled: boolean): Promise<void> {
  if (current !== session) return Promise.resolve();
  if (ending?.session === session) return ending.done;
  const name = session.processName;
  if (!cancelled || name === null || !runsStill(session)) {
    stopRobotSession();
    return Promise.resolve();
  }
  const end = (): void => {
    if (ending?.session === session) ending = null;
    // Another run launched here meanwhile has replaced the session: it is not this one's to end.
    if (current === session) stopRobotSession();
  };
  // Whatever happens to the attempts (a subscriber that throws), the session does not stay for ever.
  const done = stopCancelled(session, name).then(end, end);
  ending = { session, done };
  return done;
}

/**
 * The run was cancelled from this tab and the platform accepted it (lib/robot-launch.ts):
 * if it is the session's run, it ends as for a cancel learnt from the platform. If another
 * launch has replaced the run's session, whenever that happened, the job this tab started
 * for the run is still that run's to stop (found by run id; by job, as always), and the
 * newer run keeps its session.
 */
export function endSessionOfCancelledRun(runId: number): Promise<void> {
  if (current?.runId === runId) return finishSession(current, true);
  const session = jobSessions.get(runId);
  if (session === undefined || session.processName === null) return Promise.resolve();
  return ending?.session === session ? ending.done : stopCancelled(session, session.processName);
}

/**
 * The case page's run list (components/robot/case-robot-panel.tsx), each time it changes:
 * when it shows the run this tab launched in a final status, the session ends. The list is
 * refreshed more often than the heartbeat, so it is usually the first to show a run
 * cancelled from another browser: that goes through the same stop as the heartbeat's
 * `run_cancelled`. Done, failed and expired runs have nothing to stop.
 */
export function endSessionOfFinishedRun(runs: readonly Pick<RobotRunDetail, "id" | "status">[]): void {
  const session = current;
  const run = session === null ? undefined : runs.find((candidate) => candidate.id === session.runId);
  if (session === null || run === undefined || isActiveRun(run.status)) return;
  void finishSession(session, run.status === "cancelled");
}

/**
 * Stop the process of a cancelled run. The heartbeats' answers do not ask again, so a stop
 * the robot refuses or does not answer is sent again after a heartbeat period, a few
 * times. Every attempt is for the job this session started with: once that job has ended,
 * another job of the same process (a later run launched here, a run the robot console in
 * this tab took) is never asked to stop.
 * If the job still runs after the last attempt, the tab says so on the run's card
 * (`getStopUnsureRun`), unless another run was launched here since.
 */
async function stopCancelled(session: RobotSession, processName: string): Promise<void> {
  const launchesThen = launches;
  const stillRuns = (): boolean => runsStill(session);
  for (let attempt = 1; stillRuns(); attempt += 1) {
    if (await stopJobWithin(processName)) return;
    if (attempt === CANCELLED_STOP_ATTEMPTS) break;
    await new Promise((done) => setTimeout(done, session.heartbeatSeconds * 1000));
  }
  if (!stillRuns() || launches !== launchesThen) return;
  stopUnsure = session;
  emit();
}

/**
 * Forget the jobs that ended, here and in the browser's record. A stop already being asked
 * for one of them holds its own session and sees for itself that the job is gone.
 */
function dropEndedJobs(): void {
  for (const [id, old] of jobSessions) {
    if (runsStill(old)) continue;
    jobSessions.delete(id);
    forgetLaunchedJob(id);
  }
}

/**
 * True while the job this tab started for the run has not ended, whichever run holds the
 * tab's session: the run needs no second start from here (lib/robot-launch.ts).
 */
export function followsJobOf(runId: number): boolean {
  const session = jobSessions.get(runId);
  return session !== undefined && runsStill(session);
}

/** True while the job the session started with has not ended. */
function runsStill(session: RobotSession): boolean {
  return session.processName !== null && session.job !== null && runningJobOf(session.processName) === session.job;
}

/** The run with the job Robot JS holds for its process right now: call it as soon as the start answered. */
function sessionOf(runId: number, launch: RobotLaunch): RobotSession {
  const heartbeatSeconds = launch.heartbeat_seconds > 0 ? launch.heartbeat_seconds : DEFAULT_HEARTBEAT_SECONDS;
  const processName = launch.provider === "uipath" ? launch.process_name : null;
  const job = processName === null ? null : (runningJobOf(processName) ?? null);
  return { runId, launchToken: launch.launch_token, heartbeatSeconds, processName, job };
}

/**
 * A run cancelled from this tab while Robot JS was still starting it (lib/robot-launch.ts):
 * it gets no session and no heartbeat, and the job that started after all is stopped like
 * any cancelled run's, by job and with the same attempts and message. The session of
 * another run launched here meanwhile is not touched.
 */
export function stopJobOfCancelledRun(runId: number, launch: RobotLaunch): Promise<void> {
  const session = sessionOf(runId, launch);
  return session.processName === null ? Promise.resolve() : stopCancelled(session, session.processName);
}

/** Start heartbeats and the pagehide beacon for a launched run (replaces any previous one). */
export function startRobotSession(runId: number, launch: RobotLaunch): void {
  stopRobotSession();
  const session = sessionOf(runId, launch);
  const { heartbeatSeconds } = session;
  current = session;
  stopUnsure = null;
  launches += 1;
  timer = setInterval(() => void beat(session), heartbeatSeconds * 1000);
  window.addEventListener("pagehide", onPageHide);
  // The browser's record comes last, after the heartbeat and the beacon are in place. Its
  // helpers swallow every storage failure (lib/robot-previous-session.ts): the record is
  // only for the notice of a later page, and never decides whether a session runs.
  dropEndedJobs();
  if (session.job !== null && session.processName !== null) {
    jobSessions.set(runId, session);
    rememberLaunchedJob(runId, session.processName);
  }
  emit();
}

/** End the session: no more heartbeats (the run is over, or another run is launched here). */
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

/**
 * The cancelled run whose robot this tab could not stop: until its job ends after all (a
 * stop taken late; lib/robot-js.ts says when, and the subscribers are told) or the next
 * launch here.
 */
export function getStopUnsureRun(): number | null {
  return stopUnsure !== null && runsStill(stopUnsure) ? stopUnsure.runId : null;
}

// A job that ended is forgotten at once, and may be the one a message is about: the
// subscribers read again.
subscribeRobotJobs(() => {
  dropEndedJobs();
  if (stopUnsure !== null) emit();
});

export function subscribeRobotSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
