"use client";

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

export type RobotJsOutcome = "started" | "missing" | "processMissing" | "failed";

let loading: Promise<RobotSdk | null> | null = null;
/** Resolves the launch that is waiting when the SDK reports `missing-components`. */
let onMissingComponents: (() => void) | null = null;

/** Turn telemetry off. Must run before any other SDK call. */
export function configureRobotJs(sdk: Pick<RobotSdk, "settings" | "on">): void {
  sdk.settings.disableTelemetry = true;
  sdk.on("missing-components", () => onMissingComponents?.());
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
 * The processes this tab started whose jobs have not all ended, by process name. Robot JS
 * 1.3.3 stops by process (`stopProcess(process)`), not by job: this is the handle a stop
 * needs, and jobs of one process cannot be told apart. `jobs`: how many are still running
 * (a second start never makes the first one unstoppable). `stop`: the stop request sent
 * for the running jobs, kept once the robot took it.
 */
interface Running {
  sdk: RobotSdk;
  process: RobotProcess;
  jobs: number;
  stop: Promise<boolean> | null;
}
const running = new Map<string, Running>();

/** A start: the outcome and, once started, whether the job ended well (false: faulted or stopped). */
export type RobotJsStart =
  | { outcome: "started"; finished: Promise<boolean> }
  | { outcome: Exclude<RobotJsOutcome, "started"> };

/**
 * Start the launch block's process on the local attended robot (`createJob` + `startJob`,
 * @uipath/robot 1.3.3). `startJob`'s promise settles when the job ends: `finished` carries
 * that, and never the job's output or its error (they may hold the run's token).
 */
export async function startWithRobotJs(launch: RobotLaunch): Promise<RobotJsStart> {
  const sdk = await loadRobotJs();
  if (!sdk) return { outcome: "missing" };
  const result = await withMissingComponents(async () => {
    sdk.init();
    const process = (await sdk.getProcesses()).find((p) => p.name === launch.process_name);
    if (!process) return "processMissing" as const;
    const job = sdk.createJob(process.id, launch.input_arguments);
    const held = running.get(process.name) ?? { sdk, process, jobs: 0, stop: null };
    const ended = (ok: boolean) => (): boolean => {
      held.jobs -= 1;
      if (held.jobs === 0 && running.get(process.name) === held) running.delete(process.name);
      return ok;
    };
    const finished = sdk.startJob(job).then(ended(true), ended(false));
    held.jobs += 1;
    held.stop = null; // a stop the robot took was for the jobs before this one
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
  held.stop ??= Promise.resolve()
    .then(() => held.sdk.stopProcess(held.process))
    .then(
      () => true,
      () => ((held.stop = null), false),
    );
  return held.stop;
}

/** Run an SDK call; "missing" if the SDK reports missing components first, "failed" on error. */
async function withMissingComponents<T>(call: () => Promise<T>): Promise<T | "missing" | "failed"> {
  const missing = new Promise<"missing">((resolve) => {
    onMissingComponents = () => resolve("missing");
  });
  try {
    return await Promise.race([call(), missing]);
  } catch {
    return "failed";
  } finally {
    onMissingComponents = null;
  }
}
