"use client";

import { acquireProcessLock, type ProcessLock } from "./robot-process-lock";
import type { RobotLaunch } from "@/types";

/**
 * UiPath Robot JavaScript SDK (Robot JS), from npm `@uipath/robot` pinned at 1.3.3.
 *
 * Telemetry: the SDK sends events and errors to UiPath's Application Insights unless
 * `settings.disableTelemetry` is true. It is set right after the import, before init()
 * or any other call, and must never be removed (robot-js.test.ts fails without it):
 * the job's input arguments carry the run's callback token.
 *
 * Never log or show `input_arguments` or tokens: errors map to fixed Arabic messages.
 */
type RobotSdk = (typeof import("@uipath/robot"))["UiPathRobot"];

/**
 * "busy": this tab already runs, starts or stops the same process (`isBusy`), or another tab
 * of this browser runs it (lib/robot-process-lock.ts), so nothing was started.
 */
export type RobotJsOutcome = "started" | "missing" | "processMissing" | "busy" | "failed";

let loading: Promise<RobotSdk | null> | null = null;
/**
 * The calls waiting when the SDK reports `missing-components`, each with its own entry: the
 * event answers all of them, and a call that settles removes only its own.
 */
const missingWaiters = new Set<() => void>();
/** Told each time a job this tab started ends (lib/robot-session.ts). */
const jobListeners = new Set<() => void>();

/** Turn telemetry off. Must run before any other SDK call. */
export function configureRobotJs(sdk: Pick<RobotSdk, "settings" | "on">): void {
  sdk.settings.disableTelemetry = true;
  sdk.on("missing-components", () => {
    for (const answer of [...missingWaiters]) answer();
  });
}

/** Load the SDK once, in the browser only (it touches `window` when imported). */
export function loadRobotJs(): Promise<RobotSdk | null> {
  if (typeof window === "undefined") return Promise.resolve(null);
  loading ??= import("@uipath/robot")
    .then(({ UiPathRobot }) => {
      configureRobotJs(UiPathRobot);
      return UiPathRobot;
    })
    .catch(() => {
      loading = null;
      return null;
    });
  return loading;
}

export interface RobotJsCheck {
  status: "ok" | "missing" | "failed";
  /** Robot process names published to this PC's robot. */
  names: string[];
}

/** Diagnostics: can this browser reach the local robot, and which processes does it have? */
export async function checkRobotJs(): Promise<RobotJsCheck> {
  const sdk = await loadRobotJs();
  if (!sdk) return { status: "missing", names: [] };
  const result = await withMissingComponents(async () => {
    sdk.init();
    return (await sdk.getProcesses()).map((p) => p.name);
  });
  return Array.isArray(result) ? { status: "ok", names: result } : { status: result, names: [] };
}

type RobotProcess = Awaited<ReturnType<RobotSdk["getProcesses"]>>[number];

/**
 * The process of each job this tab started that has not ended, by process name. Robot JS
 * 1.3.3 stops by process (`stopProcess(process)`), not by job: this is the handle a stop
 * needs, and two jobs of one process could not be told apart. `stop`: the stop request sent
 * for the job, kept once the robot took it (`taken`). `release`: frees the process for the
 * browser's other tabs (lib/robot-process-lock.ts).
 */
interface Running {
  sdk: RobotSdk;
  process: RobotProcess;
  stop: Promise<boolean> | null;
  taken: boolean;
  release: () => void;
}
const running = new Map<string, Running>();
/** Process names with a start asked of Robot JS and not answered yet. */
const starting = new Set<string>();
/** Process names with a stop request not answered yet (also after its job ended by itself). */
const stopping = new Set<string>();

/**
 * One job of a process at a time in this tab, because a stop is by process name: no start
 * is accepted while a start or a stop of the process is in flight, or while its job runs
 * and the robot has not taken a stop for it. A stop meant for one run's job can then never
 * reach another run's.
 */
function isBusy(name: string): boolean {
  const held = running.get(name);
  return starting.has(name) || stopping.has(name) || (held !== undefined && !held.taken);
}

/**
 * The job of the named process that this tab started and that has not ended, as an opaque
 * handle (null: none): the same handle means the same job, so a caller that waits can tell
 * its job from a later one of the same process.
 */
export function runningJobOf(processName: string): object | null {
  return running.get(processName) ?? null;
}

/** Call `listener` each time a job this tab started ends, until the returned function is called. */
export function subscribeRobotJobs(listener: () => void): () => void {
  jobListeners.add(listener);
  return () => void jobListeners.delete(listener);
}

/** A start: the outcome and, once started, whether the job ended well (false: faulted or stopped). */
export type RobotJsStart =
  | { outcome: "started"; finished: Promise<boolean> }
  | { outcome: Exclude<RobotJsOutcome, "started"> };

/**
 * Start the launch block's process on the local attended robot (`createJob` + `startJob`,
 * @uipath/robot 1.3.3). `startJob`'s promise settles when the job ends: `finished` carries
 * that, and never the job's output or its error (they may hold the run's token).
 *
 * The process's lock among the browser's tabs is taken first and kept for as long as the
 * job keeps this tab busy (`isBusy`): until it ends, or the robot took a stop for it. While
 * another tab holds it, nothing is started here ("busy").
 */
export async function startWithRobotJs(launch: RobotLaunch): Promise<RobotJsStart> {
  const name = launch.process_name;
  if (isBusy(name)) return { outcome: "busy" };
  starting.add(name);
  let lock: ProcessLock | null = null;
  try {
    lock = await acquireProcessLock(name);
    if (lock === null) return { outcome: "busy" };
    const started = await startProcess(launch);
    if (started.outcome === "started") {
      // The job has the lock now: it is freed when the job ends, not when the start answered,
      // or when the robot took its stop (a job whose end Robot JS never reports must not keep
      // the process from this tab or the others for ever).
      const job = running.get(name);
      if (job) job.release = lock.release;
      void started.finished.then(lock.release);
      lock = null;
    }
    return started;
  } finally {
    lock?.release();
    starting.delete(name);
  }
}

async function startProcess(launch: RobotLaunch): Promise<RobotJsStart> {
  const sdk = await loadRobotJs();
  if (!sdk) return { outcome: "missing" };
  const result = await withMissingComponents(async (lost) => {
    sdk.init();
    const process = (await sdk.getProcesses()).find((p) => p.name === launch.process_name);
    // Answered after the caller was told "missing": the name is free again and may hold
    // another job, so nothing is started or recorded here (no await from here to the record).
    if (lost()) return "missing" as const;
    if (!process) return "processMissing" as const;
    const job = sdk.createJob(process.id, launch.input_arguments);
    // A new record per job: an older job the robot was told to stop keeps its own.
    const held: Running = { sdk, process, stop: null, taken: false, release: () => undefined };
    const ended = (ok: boolean) => (): boolean => {
      if (running.get(process.name) === held) running.delete(process.name);
      for (const listener of [...jobListeners]) listener();
      return ok;
    };
    const finished = sdk.startJob(job).then(ended(true), ended(false));
    running.set(process.name, held);
    return { finished };
  });
  return typeof result === "string" ? { outcome: result } : { outcome: "started", finished: result.finished };
}

/**
 * Start the process without waiting for the job: it ends when the robot finishes, and the
 * robot reports through the platform callbacks.
 */
export async function launchWithRobotJs(launch: RobotLaunch): Promise<RobotJsOutcome> {
  return (await startWithRobotJs(launch)).outcome;
}

/**
 * Stop the named process, if this tab started it and its job has not ended, on the local
 * robot (`UiPathRobot.stopProcess`): a stop never reaches another process. The caller asks
 * only for a run whose job it still follows (lib/robot-console.ts). True once the
 * robot took the stop, also when asked again later (an answer that came after the caller
 * stopped waiting is not lost). False when no such process started here is running, or the
 * stop failed: the next call sends it again. One request at a time, and none after the
 * robot took one. The SDK's answer or error is never logged or returned.
 */
export async function stopCurrentProcess(processName: string): Promise<boolean> {
  const held = running.get(processName);
  if (!held) return false;
  if (held.stop) return held.stop;
  stopping.add(processName);
  held.stop = Promise.resolve()
    .then(() => held.sdk.stopProcess(held.process))
    .then(
      () => true,
      () => false,
    )
    .then((taken) => {
      // Answered, whatever happened to the job meanwhile. A refused request is forgotten:
      // the next call sends it again.
      stopping.delete(processName);
      held.taken = taken;
      if (taken) held.release();
      else held.stop = null;
      return taken;
    });
  return held.stop;
}

/**
 * Run an SDK call; "missing" if the SDK reports missing components first, "failed" on error.
 * The call may still be running when "missing" is answered: `lost()` tells it so, and it
 * must then start nothing.
 */
async function withMissingComponents<T>(
  call: (lost: () => boolean) => Promise<T>,
): Promise<T | "missing" | "failed"> {
  let answered = false;
  let waiter = (): void => undefined;
  const missing = new Promise<"missing">((resolve) => {
    waiter = () => {
      answered = true; // at once: the call may be answered in this same task
      resolve("missing");
    };
  });
  missingWaiters.add(waiter);
  try {
    return await Promise.race([call(() => answered), missing]);
  } catch {
    return "failed";
  } finally {
    answered = true;
    missingWaiters.delete(waiter);
  }
}
