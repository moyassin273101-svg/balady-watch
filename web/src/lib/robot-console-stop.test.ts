import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ALLOWED, settle, started } from "./robot-console.fixture";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

/** A console that runs run 7; the next beat (30 s) is what the test makes of it. */
async function running(heartbeatSeconds = 30) {
  const ctx = await started({ heartbeat_seconds: heartbeatSeconds });
  ctx.ready(7);
  await settle();
  expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(7);
  return ctx;
}

describe("the heartbeat says stop_run for the current run", () => {
  it("stops the process once, clears busy and beats as idle", async () => {
    const { robotConsole, deps } = await running();
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.robot.stop.mock.calls).toEqual([[ALLOWED]]);
    const state = robotConsole.getSnapshot();
    expect(state.current).toBeNull();
    expect(state.heartbeatFailed).toBe(false);
    expect(state.error).toEqual({ key: "stopped", run: 7, process: ALLOWED });
    expect(state.history.map((item) => [item.runId, item.outcome])).toEqual([[7, "stopped"]]);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(null);
  });

  it("records the stopped run once when the robot never ends its job", async () => {
    const { robotConsole, deps, jobs } = await running();
    deps.robot.stop.mockResolvedValueOnce(true); // the stop is taken; the job's promise stays open
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(robotConsole.getSnapshot().current).toBeNull();
    jobs.get(ALLOWED)?.(false); // it ends later: no second record, no "faulted"
    await settle();
    const state = robotConsole.getSnapshot();
    expect(state.history.map((item) => item.outcome)).toEqual(["stopped"]);
    expect(state.error?.key).toBe("stopped");
  });

  it("takes the next run after the stop", async () => {
    const { robotConsole, deps, ready } = await running();
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.reserve).toHaveBeenLastCalledWith(8);
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
  });

  it("does nothing on a stop that comes again or late", async () => {
    const { robotConsole, deps } = await running(5);
    let taken: (ok: boolean) => void = () => undefined;
    deps.robot.stop.mockImplementationOnce(() => new Promise<boolean>((resolve) => (taken = resolve)));
    deps.heartbeat.mockResolvedValue("stop");
    await vi.advanceTimersByTimeAsync(5000);
    await vi.advanceTimersByTimeAsync(5000); // again, while the first stop still waits
    expect(deps.robot.stop).toHaveBeenCalledTimes(1);
    taken(true);
    await settle();
    expect(robotConsole.getSnapshot().current).toBeNull();
    await vi.advanceTimersByTimeAsync(60_000); // late: the device is idle, "stop" has no run
    expect(deps.robot.stop).toHaveBeenCalledTimes(1);
    expect(robotConsole.getSnapshot().history).toHaveLength(1);
    expect(robotConsole.getSnapshot().heartbeatFailed).toBe(false);
  });

  it("stays busy and asks again on the next beat when the robot does not take the stop", async () => {
    const { robotConsole, deps, ready } = await running();
    ready(8);
    deps.robot.stop.mockResolvedValueOnce(false);
    deps.heartbeat.mockResolvedValue("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
    expect(robotConsole.getSnapshot().error).toEqual({ key: "stopFailed", run: 7, process: ALLOWED });
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    deps.heartbeat.mockResolvedValue("ok");
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.robot.stop).toHaveBeenCalledTimes(2);
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
  });

  it("stays busy when Robot JS never answers the stop", async () => {
    const { robotConsole, deps } = await running();
    deps.robot.stop.mockImplementationOnce(() => new Promise<boolean>(() => undefined));
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000 + 20_000);
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
    expect(robotConsole.getSnapshot().error?.key).toBe("stopFailed");
  });

  it("frees the PC on the next beat when the robot took the stop after the time limit", async () => {
    const { robotConsole, deps } = await running();
    let taken: (ok: boolean) => void = () => undefined;
    const late = new Promise<boolean>((resolve) => (taken = resolve));
    deps.robot.stop.mockImplementation(() => late); // Robot JS: one request, the same answer to all
    deps.heartbeat.mockResolvedValue("stop");
    await vi.advanceTimersByTimeAsync(30_000 + 20_000);
    expect(robotConsole.getSnapshot().error?.key).toBe("stopFailed");
    taken(true); // nobody waits for it any more; the job's promise stays open
    await vi.advanceTimersByTimeAsync(10_000);
    const state = robotConsole.getSnapshot();
    expect(state.current).toBeNull();
    expect(state.history.map((item) => item.outcome)).toEqual(["stopped"]);
  });

  it("records a fault, not a stop, when the job faulted and the robot did not take the stop", async () => {
    const { robotConsole, deps, jobs } = await running();
    let taken: (ok: boolean) => void = () => undefined;
    deps.robot.stop.mockImplementationOnce(() => new Promise<boolean>((resolve) => (taken = resolve)));
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    jobs.get(ALLOWED)?.(false);
    await settle();
    expect(robotConsole.getSnapshot().history).toHaveLength(0); // not classified before the stop answers
    taken(false);
    await settle();
    const state = robotConsole.getSnapshot();
    expect(state.history.map((item) => item.outcome)).toEqual(["faulted"]);
    expect(state.error?.key).toBe("faulted");
    expect(state.current).toBeNull();
  });

  it("keeps a job that ended well on its own while the stop waited", async () => {
    const { robotConsole, deps, jobs } = await running();
    let taken: (ok: boolean) => void = () => undefined;
    deps.robot.stop.mockImplementationOnce(() => new Promise<boolean>((resolve) => (taken = resolve)));
    deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    jobs.get(ALLOWED)?.(true);
    await settle();
    taken(false);
    await settle();
    const state = robotConsole.getSnapshot();
    expect(state.history.map((item) => item.outcome)).toEqual(["finished"]);
    expect(state.error).toBeNull();
    expect(state.current).toBeNull();
  });
});
