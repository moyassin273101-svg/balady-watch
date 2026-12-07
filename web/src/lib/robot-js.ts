"use client";

import type { RobotLaunch } from "@/types";

/**
 * The parts of the UiPath Robot JavaScript SDK (Robot JS) the platform uses, as described
 * in docs/DECISIONS.md (2026-12-07): init(), getProcesses(), createJob() + startJob().
 * The SDK is loaded as a script (`window.UiPathRobot`); without it, uipath runs cannot start.
 */
interface RobotJsProcess {
  id: string;
  name: string;
}

interface RobotJs {
  init?: () => void;
  getProcesses: () => Promise<RobotJsProcess[]>;
  createJob: (processId: string, inputArguments: Record<string, string>) => unknown;
  startJob: (job: unknown) => Promise<unknown>;
}

export type RobotJsOutcome = "started" | "missing" | "processMissing" | "failed";

export function getRobotJs(): RobotJs | null {
  const sdk = (globalThis as { UiPathRobot?: RobotJs }).UiPathRobot;
  return sdk && typeof sdk.getProcesses === "function" ? sdk : null;
}

/**
 * Start the launch block's process on the local attended robot. The job is not awaited:
 * it ends when the robot finishes, and the robot reports through the platform callbacks.
 */
export async function launchWithRobotJs(launch: RobotLaunch): Promise<RobotJsOutcome> {
  const sdk = getRobotJs();
  if (!sdk) return "missing";
  try {
    sdk.init?.();
    const processes = await sdk.getProcesses();
    const process = processes.find((p) => p.name === launch.process_name);
    if (!process) return "processMissing";
    const job = sdk.createJob(process.id, launch.input_arguments);
    void sdk.startJob(job).catch(() => undefined);
    return "started";
  } catch {
    return "failed";
  }
}
