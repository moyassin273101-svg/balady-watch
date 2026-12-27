import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ALLOWED, config, reservation, settle, setup, started } from "./robot-console.fixture";
import { ROBOT_ANSWER_MS, type ApiResult } from "./robot-console-state";
import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import type { ConsoleReservation } from "@/types";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

describe("reconnect while a run is being reserved or started", () => {
  /** A reserve or a start the test answers when it chooses. */
  function held<T>(): { promise: Promise<T>; answer: (value: T) => void } {
    let answer: (value: T) => void = () => undefined;
    const promise = new Promise<T>((resolve) => (answer = resolve));
    return { promise, answer };
  }

  it("starts the reserved run once, and nothing else, after a reconnect during the reserve", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    const reserve = held<ApiResult<ConsoleReservation>>();
    deps.reserve.mockReturnValueOnce(reserve.promise);
    ready(7);
    await settle();
    robotConsole.restart();
    await settle();
    ready(7); // the new stream sends the still-ready runs again
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    reserve.answer(reservation(7));
    await settle();
    expect(deps.robot.start).toHaveBeenCalledTimes(1);
    expect(robotConsole.getSnapshot()).toMatchObject({ current: { runId: 7 }, waiting: 1 });
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    jobs.get(ALLOWED)?.(true);
    await settle();
    expect(deps.reserve).toHaveBeenLastCalledWith(8);
  });

  it("shows the job that really started when the reconnect came during the start", async () => {
    const { robotConsole, deps, ready } = await started();
    const start = held<RobotJsStart>();
    const job = held<boolean>();
    deps.robot.start.mockReturnValueOnce(start.promise);
    ready(7);
    await settle();
    robotConsole.restart();
    await settle();
    ready(8);
    await settle();
    expect(robotConsole.getSnapshot().current).toBeNull();
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    start.answer({ outcome: "started", finished: job.promise });
    await settle();
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
    expect(deps.robot.start).toHaveBeenCalledTimes(1);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(7);

    job.answer(true);
    await settle();
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
    expect(robotConsole.getSnapshot().history).toMatchObject([{ runId: 7, outcome: "finished" }]);
  });

  it("starts nothing when the page was left before the reserve came back", async () => {
    const { robotConsole, deps, ready } = await started();
    const reserve = held<ApiResult<ConsoleReservation>>();
    deps.reserve.mockReturnValueOnce(reserve.promise);
    ready(7);
    await settle();
    robotConsole.stop();
    reserve.answer(reservation(7));
    await settle();
    expect(deps.robot.start).not.toHaveBeenCalled();
    expect(robotConsole.getSnapshot().current).toBeNull();
  });
});

describe("Robot JS does not answer", () => {
  const never = <T,>(): Promise<T> => new Promise(() => undefined);

  it("leaves «جارٍ الفحص» after the time limit, and a recheck works", async () => {
    const ctx = setup();
    ctx.deps.robot.check.mockReturnValueOnce(never());
    ctx.robotConsole.start();
    await settle();
    expect(ctx.robotConsole.getSnapshot().robot).toBe("checking");

    await vi.advanceTimersByTimeAsync(ROBOT_ANSWER_MS);
    expect(ctx.robotConsole.getSnapshot().robot).toBe("noAnswer");
    expect(ctx.deps.heartbeat).toHaveBeenCalledTimes(1); // the load's one beat, no more
    ctx.ready(7);
    await settle();
    expect(ctx.deps.reserve).not.toHaveBeenCalled();

    ctx.robotConsole.recheck();
    await settle();
    expect(ctx.robotConsole.getSnapshot()).toMatchObject({ robot: "ok", current: { runId: 7 } });
  });

  it("drops the answer of an older check", async () => {
    const ctx = setup();
    let answerOld: (check: RobotJsCheck) => void = () => undefined;
    ctx.deps.robot.check.mockReturnValueOnce(new Promise((resolve) => (answerOld = resolve)));
    ctx.robotConsole.start();
    await vi.advanceTimersByTimeAsync(ROBOT_ANSWER_MS);
    ctx.robotConsole.recheck();
    await settle();
    answerOld({ status: "missing", names: [] });
    await settle();
    expect(ctx.robotConsole.getSnapshot().robot).toBe("ok");
  });

  it("gives up a start that never answers at the start timeout, and stops taking runs", async () => {
    const { robotConsole, deps, ready } = await started();
    deps.robot.start.mockReturnValueOnce(never());
    ready(7);
    ready(8);
    await vi.advanceTimersByTimeAsync(config.start_seconds * 1000);
    expect(robotConsole.getSnapshot()).toMatchObject({
      robot: "noAnswer",
      current: null,
      error: { key: "noAnswer", run: 7, process: ALLOWED },
    });
    expect(deps.reserve).toHaveBeenCalledTimes(1);
  });

  it("starts nothing else while a start is unanswered, then follows the late job by its run", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    let answer: (start: RobotJsStart) => void = () => undefined;
    let endLate: (ok: boolean) => void = () => undefined;
    deps.robot.start.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    ready(7);
    await vi.advanceTimersByTimeAsync(config.start_seconds * 1000);
    robotConsole.recheck(); // Robot JS answers again: the device looks free
    ready(8);
    await settle();
    expect(robotConsole.getSnapshot()).toMatchObject({ robot: "ok", unanswered: 7, current: null, waiting: 1 });
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    answer({ outcome: "started", finished: new Promise((resolve) => (endLate = resolve)) });
    await settle();
    expect(robotConsole.getSnapshot()).toMatchObject({ unanswered: null, current: { runId: 7 }, waiting: 1 });
    expect(deps.reserve).toHaveBeenCalledTimes(1);

    endLate(false);
    await settle();
    expect(robotConsole.getSnapshot().history).toMatchObject([{ runId: 7, outcome: "faulted" }]);
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
    jobs.get(ALLOWED)?.(true);
    await settle();
    expect(robotConsole.getSnapshot().history.map((item) => item.runId)).toEqual([8, 7]);
  });

  it("takes the next run when the late answer says nothing started", async () => {
    const { robotConsole, deps, ready } = await started();
    let answer: (start: RobotJsStart) => void = () => undefined;
    deps.robot.start.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    ready(7);
    await vi.advanceTimersByTimeAsync(config.start_seconds * 1000);
    robotConsole.recheck();
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
    answer({ outcome: "failed" });
    await settle();
    expect(robotConsole.getSnapshot()).toMatchObject({ unanswered: null, current: { runId: 8 } });
  });

  it("is in work again after a late answer, with no recheck: the beats resume and the next run is taken", async () => {
    const { robotConsole, deps, ready, jobs } = await started();
    let answer: (start: RobotJsStart) => void = () => undefined;
    deps.robot.start.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    ready(7);
    await vi.advanceTimersByTimeAsync(config.start_seconds * 1000);
    expect(robotConsole.getSnapshot().robot).toBe("noAnswer");
    answer({ outcome: "started", finished: new Promise((resolve) => jobs.set("late", resolve)) });
    await settle();
    expect(robotConsole.getSnapshot()).toMatchObject({ robot: "ok", current: { runId: 7 } });
    deps.heartbeat.mockClear();
    await vi.advanceTimersByTimeAsync(config.heartbeat_seconds * 1000);
    expect(deps.heartbeat).toHaveBeenLastCalledWith(7);
    ready(8);
    jobs.get("late")?.(true);
    await settle();
    expect(robotConsole.getSnapshot().current?.runId).toBe(8);
  });

  it("still tracks a job whose start answered after the time limit", async () => {
    const { robotConsole, deps, ready } = await started();
    let answer: (start: RobotJsStart) => void = () => undefined;
    deps.robot.start.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    ready(7);
    await vi.advanceTimersByTimeAsync(config.start_seconds * 1000);
    answer({ outcome: "started", finished: never() });
    await settle();
    expect(robotConsole.getSnapshot().current?.runId).toBe(7);
    robotConsole.recheck();
    ready(8);
    await settle();
    expect(deps.reserve).toHaveBeenCalledTimes(1);
  });
});
