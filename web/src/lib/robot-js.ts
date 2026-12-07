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

/**
 * Start the launch block's process on the local attended robot. The job is not awaited:
 * it ends when the robot finishes, and the robot reports through the platform callbacks.
 */
export async function launchWithRobotJs(launch: RobotLaunch): Promise<RobotJsOutcome> {
  const sdk = await loadRobotJs();
  if (!sdk) return "missing";
  return withMissingComponents(async () => {
    sdk.init();
    const process = (await sdk.getProcesses()).find((p) => p.name === launch.process_name);
    if (!process) return "processMissing";
    const job = sdk.createJob(process.id, launch.input_arguments);
    void sdk.startJob(job).catch(() => undefined);
    return "started";
  });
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
