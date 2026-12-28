import { vi } from "vitest";

import { RobotConsole } from "./robot-console";
import type { ApiResult, ConsoleDeps } from "./robot-console-state";
import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import type { ConsoleConfig, ConsoleReservation, RobotLaunch } from "@/types";

/** Shared by the console's test files: a fake platform and a fake Robot JS (fake timers). */
/** The fake clock: the Unix epoch (set, not parsed: lib/datetime.ts owns date parsing). */
const EPOCH = new Date();
EPOCH.setTime(0);

export const ALLOWED = "Balady_License";
export const config: ConsoleConfig = { processes: [ALLOWED], heartbeat_seconds: 30, start_seconds: 120 };

export function launch(overrides: Partial<RobotLaunch> = {}): RobotLaunch {
  return {
    provider: "uipath",
    mode: "attended",
    process_name: ALLOWED,
    launch_token: "launch-SECRET",
    heartbeat_seconds: 15,
    input_arguments: { in_BW_Input: '{"callback_token":"cb-SECRET"}' },
    ...overrides,
  };
}

export function reservation(runId: number, overrides: Partial<RobotLaunch> = {}): ApiResult<ConsoleReservation> {
  const value = { run_id: runId, action: "renew", reserved_at: "2026-12-27T09:00:00Z", launch: launch(overrides) };
  return { ok: true, value };
}

/** A fake platform and a fake Robot JS; `jobs` ends the job of a started run. */
export function setup(overrides: Partial<ConsoleConfig> = {}) {
  const jobs = new Map<string, (ok: boolean) => void>();
  const stream: Parameters<ConsoleDeps["openStream"]>[0] = { onReady: () => undefined, onStatus: () => undefined };
  const closeStream = vi.fn();
  const deps = {
    getConfig: vi.fn(async (): Promise<ApiResult<ConsoleConfig>> => ({ ok: true, value: { ...config, ...overrides } })),
    reserve: vi.fn(async (runId: number): Promise<ApiResult<ConsoleReservation>> => reservation(runId)),
    heartbeat: vi.fn<ConsoleDeps["heartbeat"]>(async () => "ok"),
    openStream: vi.fn((handlers: typeof stream) => {
      Object.assign(stream, handlers);
      return closeStream;
    }),
    robot: {
      check: vi.fn(async (): Promise<RobotJsCheck> => ({ status: "ok", names: [ALLOWED] })),
      start: vi.fn(async (l: RobotLaunch): Promise<RobotJsStart> => ({
        outcome: "started",
        finished: new Promise<boolean>((resolve) => jobs.set(l.process_name, resolve)),
      })),
      stop: vi.fn(async (processName: string): Promise<boolean> => {
        jobs.get(processName)?.(false); // a stopped job ends as a fault
        return true;
      }),
    },
    now: () => EPOCH,
  } satisfies ConsoleDeps;
  const robotConsole = new RobotConsole(deps);
  const ready = (runId: number): void => stream.onReady({ runId, action: "renew" });
  return { robotConsole, deps, stream, closeStream, ready, jobs };
}

/** Let every pending promise settle (no timer is advanced). */
export const settle = async (): Promise<void> => void (await vi.advanceTimersByTimeAsync(0));

export async function started(overrides: Partial<ConsoleConfig> = {}) {
  const ctx = setup(overrides);
  ctx.robotConsole.start();
  await settle();
  return ctx;
}
