import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RobotConsole } from "./robot-console";
import {
  isAllowedLaunch,
  OFFLINE_AFTER_MS,
  RESERVE_ATTEMPTS,
  RESERVE_RETRY_MS,
  type ApiResult,
  type ConsoleDeps,
} from "./robot-console-state";
import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import type { ConsoleConfig, ConsoleReservation, RobotLaunch } from "@/types";

const ALLOWED = "Balady_License";
const config: ConsoleConfig = { processes: [ALLOWED], heartbeat_seconds: 30, start_seconds: 120 };

function launch(overrides: Partial<RobotLaunch> = {}): RobotLaunch {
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

function reservation(runId: number, overrides: Partial<RobotLaunch> = {}): ApiResult<ConsoleReservation> {
  const value = { run_id: runId, action: "renew", reserved_at: "2026-12-27T09:00:00Z", launch: launch(overrides) };
  return { ok: true, value };
}

/** A fake platform and a fake Robot JS; `jobs` ends the job of a started run. */
function setup(overrides: Partial<ConsoleConfig> = {}) {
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
    },
    now: () => new Date(0),
  } satisfies ConsoleDeps;
  const robotConsole = new RobotConsole(deps);
  const ready = (runId: number): void => stream.onReady({ runId, action: "renew" });
  return { robotConsole, deps, stream, closeStream, ready, jobs };
}

/** Let every pending promise settle (no timer is advanced). */
const settle = async (): Promise<void> => void (await vi.advanceTimersByTimeAsync(0));

async function started(overrides: Partial<ConsoleConfig> = {}) {
  const ctx = setup(overrides);
  ctx.robotConsole.start();
  await settle();
  return ctx;
}

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

describe("on load", () => {
  it("loads the config, opens the stream and beats as idle", async () => {
    const { robotConsole, deps, stream } = await started();
    stream.onStatus("live");
    const state = robotConsole.getSnapshot();
    expect(state).toMatchObject({ phase: "ready", connection: "listening", robot: "ok", current: null });
    expect(deps.openStream).toHaveBeenCalledTimes(1);
    expect(deps.heartbeat).toHaveBeenCalledWith(null);
    expect(state.lastHeartbeatAt).toEqual(new Date(0));
  });

  it("shows the API's message when the config fails, and nothing else starts", async () => {
    const ctx = setup();
    ctx.deps.getConfig.mockResolvedValueOnce({ ok: false, status: 403, message: "ليس لديك صلاحية" });
    ctx.robotConsole.start();
    await settle();
    expect(ctx.robotConsole.getSnapshot()).toMatchObject({
      phase: "configError",
      configError: { status: 403, message: "ليس لديك صلاحية" },
    });
    expect(ctx.deps.openStream).not.toHaveBeenCalled();
    ctx.robotConsole.restart();
    await settle();
    expect(ctx.robotConsole.getSnapshot().phase).toBe("ready");
  });

  it("lists allowed processes this PC does not have", async () => {
    const { robotConsole } = await started({ processes: [ALLOWED, "Masar_Request"] });
    expect(robotConsole.getSnapshot().notInstalled).toEqual(["Masar_Request"]);
  });
});

describe("reserve on ready", () => {
  it("reserves the ready run and starts its process with the launch block", async () => {
    const { robotConsole, deps, ready } = await started();
    ready(7);
    await settle();
    expect(deps.reserve).toHaveBeenCalledWith(7);
    expect(deps.robot.start).toHaveBeenCalledWith(launch());
    expect(robotConsole.getSnapshot().current).toMatchObject({ runId: 7, action: "renew", processName: ALLOWED });
    expect(deps.heartbeat).toHaveBeenLastCalledWith(7);
  });

  it("runs one process at a time: the next run waits for the job to end", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    ready(7);
    ready(8);
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    expect(robotConsole.getSnapshot().waiting).toBe(1);

    jobs.get(ALLOWED)?.(true);
    await settle();
    expect(deps.reserve).toHaveBeenLastCalledWith(8);
    const state = robotConsole.getSnapshot();
    expect(state.current?.runId).toBe(8);
    expect(state.history).toMatchObject([{ runId: 7, outcome: "finished" }]);
    expect(state.waiting).toBe(0);
  });

  it("drops a run another owner took (409) without an error", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.reserve.mockResolvedValueOnce({ ok: false, status: 409, message: "محجوز" });
    ready(7);
    await settle();
    expect(deps.robot.start).not.toHaveBeenCalled();
    expect(robotConsole.getSnapshot()).toMatchObject({ current: null, error: null });
  });

  it("tries a failed reserve again, then gives up with the API's message", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.reserve.mockResolvedValue({ ok: false, status: 0, message: "تعذّر الاتصال" });
    ready(7);
    await vi.advanceTimersByTimeAsync(RESERVE_RETRY_MS * RESERVE_ATTEMPTS);
    expect(deps.reserve).toHaveBeenCalledTimes(RESERVE_ATTEMPTS);
    expect(robotConsole.getSnapshot().error).toEqual({ key: "reserve", run: 7, detail: "تعذّر الاتصال" });
  });

  it("reports a job that faulted and frees the device", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    ready(7);
    await settle();
    jobs.get(ALLOWED)?.(false);
    await settle();
    const state = robotConsole.getSnapshot();
    expect(state.current).toBeNull();
    expect(state.error).toEqual({ key: "faulted", run: 7, process: ALLOWED });
    expect(deps.heartbeat).toHaveBeenLastCalledWith(null);
  });

  it("ignores events and reserves nothing after stop()", async () => {
    const { robotConsole, deps, ready, closeStream } = await started();
    robotConsole.stop();
    ready(7);
    await settle();
    expect(closeStream).toHaveBeenCalled();
    expect(deps.reserve).not.toHaveBeenCalled();
  });
});

describe("leaving the page and coming back", () => {
  it("keeps the running job: nothing new is reserved until it ends", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    ready(7);
    await settle();
    robotConsole.stop();
    robotConsole.start();
    await settle();
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(7);
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    jobs.get(ALLOWED)?.(true);
    await settle();
    expect(deps.reserve).toHaveBeenLastCalledWith(8);
  });

  it("is not blocked by a reserve that never answered before the restart", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.reserve.mockReturnValueOnce(new Promise(() => undefined));
    ready(7);
    await settle();
    robotConsole.restart();
    await settle();
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenLastCalledWith(8);
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
  });
});

describe("allow-list", () => {
  it("accepts only a UiPath launch of a process the server's config names", () => {
    expect(isAllowedLaunch(config, launch())).toBe(true);
    expect(isAllowedLaunch(config, launch({ process_name: "Other" }))).toBe(false);
    expect(isAllowedLaunch(config, launch({ process_name: "balady_license" }))).toBe(false);
    expect(isAllowedLaunch(config, launch({ provider: "mock" }))).toBe(false);
    expect(isAllowedLaunch({ processes: [] }, launch())).toBe(false);
  });

  it("never starts a process outside the allow-list, and does not ask for that run again", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.reserve.mockResolvedValueOnce(reservation(7, { process_name: "Other" }));
    ready(7);
    await settle();
    expect(deps.robot.start).not.toHaveBeenCalled();
    expect(robotConsole.getSnapshot().error).toEqual({ key: "notAllowed", run: 7, process: "Other" });
    ready(7);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
  });

  it("reserves nothing when the server allows no process", async () => {
    const { deps, ready } = await started({ processes: [] });
    ready(7);
    await settle();
    expect(deps.reserve).not.toHaveBeenCalled();
  });

  it("skips a run the server refuses (403) and shows its message", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.reserve.mockResolvedValueOnce({ ok: false, status: 403, message: "غير مسموح بها" });
    ready(7);
    ready(7);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    expect(robotConsole.getSnapshot().error).toEqual({ key: "reserve", run: 7, detail: "غير مسموح بها" });
  });
});

describe("Robot JS not available", () => {
  it("reserves nothing and sends no heartbeat until a recheck passes", async () => {
    const ctx = setup();
    ctx.deps.robot.check.mockResolvedValueOnce({ status: "missing", names: [] });
    ctx.robotConsole.start();
    await settle();
    ctx.ready(7);
    await settle();
    expect(ctx.robotConsole.getSnapshot()).toMatchObject({ robot: "missing", waiting: 1 });
    expect(ctx.deps.reserve).not.toHaveBeenCalled();
    expect(ctx.deps.heartbeat).not.toHaveBeenCalled();

    ctx.robotConsole.recheck();
    await settle();
    expect(ctx.deps.reserve).toHaveBeenCalledWith(7);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(7);
  });

  it("stops taking runs when a start finds Robot JS missing", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.robot.start.mockResolvedValueOnce({ outcome: "missing" });
    ready(7);
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    expect(robotConsole.getSnapshot()).toMatchObject({
      robot: "missing",
      current: null,
      error: { key: "missing", run: 7, process: ALLOWED },
    });
  });

  it("skips a run whose process is not on this PC and takes the next", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.robot.start.mockResolvedValueOnce({ outcome: "processMissing" });
    ready(7);
    ready(8);
    await settle();
    expect(robotConsole.getSnapshot().error?.key).toBe("processMissing");
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
  });
});

describe("recheck while Robot JS answers", () => {
  it("takes again a run skipped for a process that was not published", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.robot.start.mockResolvedValueOnce({ outcome: "processMissing" });
    ready(7);
    await settle();
    ready(7); // the server released it and the stream sends it again
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    robotConsole.recheck();
    await settle();
    ready(7);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(2);
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
  });
});

describe("heartbeat and connection", () => {
  it("beats at the config's interval, with the run while one executes", async () => {
    const { deps, ready } = await started({ heartbeat_seconds: 10 });
    deps.heartbeat.mockClear();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(deps.heartbeat.mock.calls).toEqual([[null]]);
    ready(7);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(7);
  });

  it("marks a failed beat and clears it on the next good one", async () => {
    const { robotConsole, deps } = await started();
    deps.heartbeat.mockResolvedValueOnce("error");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(robotConsole.getSnapshot().heartbeatFailed).toBe(true);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(robotConsole.getSnapshot().heartbeatFailed).toBe(false);
  });

  it("beats as idle once the platform released the run, and still starts nothing new", async () => {
    const { robotConsole, deps, ready } = await started();
    ready(7);
    await settle();
    deps.heartbeat.mockResolvedValueOnce("notOwned");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(null);
    expect(robotConsole.getSnapshot().error).toEqual({ key: "released", run: 7, process: ALLOWED });
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
  });

  it("shows offline only when a dropped stream stays down", async () => {
    const { robotConsole, stream } = await started();
    stream.onStatus("live");
    stream.onStatus("reconnecting");
    stream.onStatus("live");
    await vi.advanceTimersByTimeAsync(OFFLINE_AFTER_MS);
    expect(robotConsole.getSnapshot().connection).toBe("listening");

    // Each failed attempt says "reconnecting" again: the delay counts from the first.
    stream.onStatus("reconnecting");
    await vi.advanceTimersByTimeAsync(OFFLINE_AFTER_MS - 1000);
    stream.onStatus("reconnecting");
    await vi.advanceTimersByTimeAsync(1000);
    expect(robotConsole.getSnapshot()).toMatchObject({ connection: "offline", streamError: null });
  });

  it("keeps the message of a stream that failed for good", async () => {
    const { robotConsole, stream } = await started();
    stream.onStatus("failed", "انتهت جلستك");
    expect(robotConsole.getSnapshot()).toMatchObject({ connection: "offline", streamError: "انتهت جلستك" });
  });

  it("never keeps the launch block or its tokens in the state", async () => {
    const { robotConsole, ready } = await started();
    ready(7);
    await settle();
    expect(JSON.stringify(robotConsole.getSnapshot())).not.toContain("SECRET");
  });
});
