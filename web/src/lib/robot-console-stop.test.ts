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

/** A promise the test settles. */
function deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((done) => (resolve = done));
  return { promise, resolve };
}

const outcomes = (ctx: Awaited<ReturnType<typeof running>>): string[] =>
  ctx.robotConsole.getSnapshot().history.map((item) => `${item.runId}:${item.outcome}`);

describe("the heartbeat says stop_run for the current run", () => {
  it("stops the process once, clears busy and beats as idle", async () => {
    const ctx = await running();
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ctx.deps.robot.stop.mock.calls).toEqual([[ALLOWED]]);
    const state = ctx.robotConsole.getSnapshot();
    expect(state.current).toBeNull();
    expect(state.heartbeatFailed).toBe(false);
    expect(state.error).toEqual({ key: "stopped", run: 7, process: ALLOWED });
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
    expect(ctx.deps.heartbeat).toHaveBeenLastCalledWith(null);
  });

  it("takes the next run once the stopped job has ended", async () => {
    const ctx = await running();
    ctx.ready(8);
    await settle();
    expect(ctx.deps.reserve).toHaveBeenCalledTimes(1);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000); // the fixture's stop ends the job
    expect(ctx.deps.reserve).toHaveBeenLastCalledWith(8);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
  });

  it("does nothing on a stop that comes again or late", async () => {
    const ctx = await running(5);
    const taken = deferred<boolean>();
    ctx.deps.robot.stop.mockImplementationOnce(() => taken.promise);
    ctx.deps.heartbeat.mockResolvedValue("stop");
    await vi.advanceTimersByTimeAsync(5000);
    await vi.advanceTimersByTimeAsync(5000); // again, while the first stop still waits
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(1);
    taken.resolve(true);
    await settle();
    expect(ctx.robotConsole.getSnapshot().current).toBeNull();
    await vi.advanceTimersByTimeAsync(60_000); // late: the device is idle, "stop" has no run
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(1);
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
    expect(ctx.robotConsole.getSnapshot().heartbeatFailed).toBe(false);
  });

  it("drops a stop answered for an older run: the run started since is not stopped", async () => {
    const ctx = await running();
    const answer = deferred<"stop">();
    ctx.deps.heartbeat.mockImplementationOnce(() => answer.promise); // the beat that reports run 7
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ctx.deps.heartbeat).toHaveBeenLastCalledWith(7);
    ctx.jobs.get(ALLOWED)?.(true); // run 7 ends on its own
    ctx.ready(8);
    await settle();
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
    answer.resolve("stop"); // the platform's answer about run 7, late
    await settle();
    expect(ctx.deps.robot.stop).not.toHaveBeenCalled();
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
  });
});

describe("after the robot took the stop", () => {
  it("starts nothing else until the stopped job ends", async () => {
    const ctx = await running();
    ctx.ready(8);
    ctx.deps.robot.stop.mockResolvedValueOnce(true); // taken; the job's promise is still open
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ctx.robotConsole.getSnapshot().current).toBeNull();
    expect(ctx.deps.reserve).toHaveBeenCalledTimes(1);
    ctx.jobs.get(ALLOWED)?.(false); // it ends: no second record, no "faulted", the next run starts
    await settle();
    expect(ctx.deps.reserve).toHaveBeenLastCalledWith(8);
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
    expect(ctx.robotConsole.getSnapshot().error?.key).toBe("stopped");
  });

  it("takes the next run after the settle time when the stopped job never ends", async () => {
    const ctx = await running();
    ctx.ready(8);
    ctx.deps.robot.stop.mockResolvedValueOnce(true);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000 + 9000);
    expect(ctx.deps.reserve).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1000);
    expect(ctx.deps.reserve).toHaveBeenLastCalledWith(8);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
  });
});

describe("the robot does not take the stop", () => {
  it("stays busy and asks again by itself until the robot takes it", async () => {
    const ctx = await running();
    ctx.ready(8);
    ctx.deps.robot.stop.mockResolvedValueOnce(false);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(7);
    expect(ctx.robotConsole.getSnapshot().error).toEqual({ key: "stopFailed", run: 7, process: ALLOWED });
    expect(ctx.deps.reserve).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(10_000); // no beat in between: the retry is the console's own
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(2);
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
  });

  it("still asks again when the platform says meanwhile that the run is not this device's", async () => {
    const ctx = await running(5);
    ctx.deps.robot.stop.mockResolvedValueOnce(false);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop").mockResolvedValueOnce("notOwned");
    await vi.advanceTimersByTimeAsync(5000 + 5000); // stop refused, then 404: beats go on as idle
    expect(ctx.deps.heartbeat).toHaveBeenLastCalledWith(null);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(7);
    await vi.advanceTimersByTimeAsync(5000);
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(2);
    expect(ctx.robotConsole.getSnapshot().current).toBeNull();
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
  });

  it("frees the PC when the robot took the stop after the time limit", async () => {
    const ctx = await running();
    const late = deferred<boolean>();
    ctx.deps.robot.stop.mockImplementation(() => late.promise); // Robot JS: one request, one answer for all
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000 + 20_000);
    expect(ctx.robotConsole.getSnapshot().error?.key).toBe("stopFailed");
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(7);
    late.resolve(true); // nobody waits for it any more; the job's promise stays open
    await vi.advanceTimersByTimeAsync(10_000);
    expect(ctx.robotConsole.getSnapshot().current).toBeNull();
    expect(outcomes(ctx)).toEqual(["7:stopped"]);
  });
});

describe("the job ends on its own while its stop waits", () => {
  it("records a fault, not a stop, when the robot did not take the stop", async () => {
    const ctx = await running();
    const taken = deferred<boolean>();
    ctx.deps.robot.stop.mockImplementationOnce(() => taken.promise);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    ctx.jobs.get(ALLOWED)?.(false);
    await settle();
    expect(outcomes(ctx)).toEqual([]); // not classified before the stop answers
    taken.resolve(false);
    await settle();
    expect(outcomes(ctx)).toEqual(["7:faulted"]);
    expect(ctx.robotConsole.getSnapshot().error?.key).toBe("faulted");
    expect(ctx.robotConsole.getSnapshot().current).toBeNull();
  });

  it("keeps a job that ended well", async () => {
    const ctx = await running();
    const taken = deferred<boolean>();
    ctx.deps.robot.stop.mockImplementationOnce(() => taken.promise);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000);
    ctx.jobs.get(ALLOWED)?.(true);
    await settle();
    taken.resolve(false);
    await settle();
    expect(outcomes(ctx)).toEqual(["7:finished"]);
    expect(ctx.robotConsole.getSnapshot().error).toBeNull();
  });

  it("asks for no further stop once the job ended: the next run of that process is left alone", async () => {
    const ctx = await running();
    ctx.ready(8);
    ctx.deps.robot.stop.mockResolvedValueOnce(false);
    ctx.deps.heartbeat.mockResolvedValueOnce("stop");
    await vi.advanceTimersByTimeAsync(30_000); // refused: a retry is due in 10 s
    ctx.jobs.get(ALLOWED)?.(false); // run 7's job ends before it
    await vi.advanceTimersByTimeAsync(10_000);
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(1);
    expect(outcomes(ctx)).toEqual(["7:faulted"]);
    expect(ctx.robotConsole.getSnapshot().current?.runId).toBe(8);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(ctx.deps.robot.stop).toHaveBeenCalledTimes(1);
  });
});
