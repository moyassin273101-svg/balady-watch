import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const robot = vi.hoisted(() => ({
  sendHeartbeat: vi.fn(),
  abandonRun: vi.fn(),
  cancelRobotRun: vi.fn(),
  relaunchRobotRun: vi.fn(),
}));
vi.mock("./robot", () => robot);
const robotJs = vi.hoisted(() => ({
  launchWithRobotJs: vi.fn(),
  stopCurrentProcess: vi.fn(),
  runningJobOf: vi.fn(),
  subscribeRobotJobs: vi.fn(),
}));
vi.mock("./robot-js", () => robotJs);

import { fakeLocks, fakeStorage, type FakeLocks } from "./robot-locks.fixture";
import type { RobotLaunch, RobotRunStarted } from "@/types";

type Launch = typeof import("./robot-launch");
type Session = typeof import("./robot-session");
let lib: Launch & Session;

const KEY = "balady-watch:robot-launched-job:";
/** The job Robot JS holds for each process, as lib/robot-js.ts would say it. */
let jobs: Record<string, object | null>;
let storage: ReturnType<typeof fakeStorage>;

function launch(process_name = "Balady_License"): RobotLaunch {
  return {
    provider: "uipath",
    mode: "attended",
    process_name,
    launch_token: "tok",
    heartbeat_seconds: 15,
    input_arguments: { in_BW_Input: "{}" },
  };
}

function started(run_id: number, process?: string): RobotRunStarted {
  return { run_id, status: "ready", queue_position: null, start_before: null, launch: launch(process) };
}

/** A job of the tab ended: what lib/robot-js.ts tells its subscribers. */
function jobEnded(process: string): void {
  jobs[process] = null;
  robotJs.subscribeRobotJobs.mock.calls.at(-1)?.[0]();
}

function recorded(): number[] {
  const keys = [...storage.values.keys()].filter((key) => key.startsWith(KEY));
  return keys.map((key) => Number(key.slice(KEY.length))).sort((x, y) => x - y);
}

beforeEach(async () => {
  vi.resetModules();
  lib = { ...(await import("./robot-launch")), ...(await import("./robot-session")) };
  vi.useFakeTimers();
  storage = fakeStorage();
  vi.stubGlobal("window", { addEventListener: vi.fn(), removeEventListener: vi.fn(), localStorage: storage });
  vi.stubGlobal("navigator", {});
  jobs = { Balady_License: { job: "A" }, Masar_Clearance: { job: "B" } };
  robotJs.runningJobOf.mockImplementation((name: string) => jobs[name] ?? null);
  robotJs.launchWithRobotJs.mockResolvedValue("started");
  robotJs.stopCurrentProcess.mockResolvedValue(true);
  robot.sendHeartbeat.mockResolvedValue("ok");
  robot.cancelRobotRun.mockResolvedValue(undefined);
});

afterEach(() => {
  lib.stopRobotSession();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

/** Run 7's job runs (still `ready` on the platform), then run 8 takes the tab's session. */
async function sevenThenEight(): Promise<void> {
  await lib.launchStartedRun(started(7));
  await lib.launchStartedRun(started(8, "Masar_Clearance"));
  expect(lib.getRobotSession()?.runId).toBe(8);
}

describe("the run button that comes back on the card of a run whose job still runs", () => {
  it("sends nothing: no new launch block, no cancel, and the robot keeps its tokens", async () => {
    await sevenThenEight();
    robotJs.launchWithRobotJs.mockClear();
    await expect(lib.launchRunFromCard(7)).resolves.toBe(lib.ALREADY_RUNNING);
    expect(robot.relaunchRobotRun).not.toHaveBeenCalled();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(lib.getRobotSession()?.runId).toBe(8);
  });

  it("launches the run again once its job has ended", async () => {
    await sevenThenEight();
    jobEnded("Balady_License");
    robot.relaunchRobotRun.mockResolvedValue(started(7));
    jobs.Balady_License = { job: "A2" };
    await expect(lib.launchRunFromCard(7)).resolves.toBeNull();
    expect(robot.relaunchRobotRun).toHaveBeenCalledWith(7);
    expect(lib.getRobotSession()?.runId).toBe(7);
  });

  it("still cancels and stops run 7's own job from its card, and run 8 keeps its session", async () => {
    await sevenThenEight();
    await lib.launchRunFromCard(7);
    await lib.cancelRunFromCard(7);
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledWith("Balady_License");
    expect(lib.getRobotSession()?.runId).toBe(8);
  });
});

describe("the run button on the same card in another tab of the browser", () => {
  let locks: FakeLocks;
  /** Another tab follows a job of the run: it holds the run's lock. */
  function otherTabFollows(runId: number): void {
    locks.held.add(`balady-watch:robot-run:${runId}`);
  }
  beforeEach(() => {
    locks = fakeLocks();
    vi.stubGlobal("navigator", { locks });
  });

  it("sends nothing while the other tab's job for the run still runs", async () => {
    otherTabFollows(7);
    await expect(lib.launchRunFromCard(7)).resolves.toBe(lib.ALREADY_RUNNING_ELSEWHERE);
    expect(robot.relaunchRobotRun).not.toHaveBeenCalled();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
  });

  it("launches once no tab holds the run's lock any more (the other tab was closed)", async () => {
    robot.relaunchRobotRun.mockResolvedValue(started(7));
    await expect(lib.launchRunFromCard(7)).resolves.toBeNull();
    expect(robot.relaunchRobotRun).toHaveBeenCalledWith(7);
  });

  it("launches a run while another tab follows another run of the same process: the lock is the run's", async () => {
    otherTabFollows(5);
    locks.held.add("balady-watch:robot-process:Balady_License");
    robot.relaunchRobotRun.mockResolvedValue(started(7));
    await lib.launchRunFromCard(7);
    expect(robot.relaunchRobotRun).toHaveBeenCalledWith(7);
  });

  it("frees the card for a second try after the answer", async () => {
    otherTabFollows(7);
    await lib.launchRunFromCard(7);
    await expect(lib.launchRunFromCard(7)).resolves.toBe(lib.ALREADY_RUNNING_ELSEWHERE);
  });

  it("holds the run's lock from before the start until the run's job ended", async () => {
    let heldAtStart = false;
    robotJs.launchWithRobotJs.mockImplementation(() => {
      heldAtStart = locks.held.has("balady-watch:robot-run:7");
      return Promise.resolve("started");
    });
    await lib.launchStartedRun(started(7));
    expect(heldAtStart).toBe(true);
    await lib.launchStartedRun(started(8, "Masar_Clearance")); // the session moves on, the job runs
    expect(locks.held.has("balady-watch:robot-run:7")).toBe(true);
    jobEnded("Balady_License");
    await vi.waitFor(() => expect(locks.held.has("balady-watch:robot-run:7")).toBe(false));
    expect(locks.held.has("balady-watch:robot-run:8")).toBe(true);
  });

  it("starts and cancels nothing when another tab took the run's lock during the launch request", async () => {
    robot.relaunchRobotRun.mockImplementation(() => {
      otherTabFollows(7); // after this card's own check, before the block arrived here
      return Promise.resolve(started(7));
    });
    robotJs.launchWithRobotJs.mockResolvedValue("busy"); // what Robot JS would have said
    await expect(lib.launchRunFromCard(7)).resolves.toBe(lib.ALREADY_RUNNING_ELSEWHERE);
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    expect(lib.getRobotSession()).toBeNull();
    expect(locks.held.has("balady-watch:robot-run:7")).toBe(true); // the other tab's, not given back
  });

  it("starts no job for a run cancelled while its lock was asked for, and gives the lock back", async () => {
    let grant: () => void = () => undefined;
    const request = locks.request;
    locks.request = async (...args) => {
      await new Promise<void>((resolve) => (grant = resolve));
      return request(...args);
    };
    const launched = lib.launchStartedRun(started(7));
    await vi.advanceTimersByTimeAsync(0);
    await lib.cancelRunFromCard(7);
    grant();
    await expect(launched).resolves.toBeNull();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(lib.getRobotSession()).toBeNull();
    await vi.waitFor(() => expect(locks.held.size).toBe(0));
  });

  it("gives the run's lock back when nothing was started", async () => {
    robotJs.launchWithRobotJs.mockResolvedValue("busy");
    await lib.launchStartedRun(started(7));
    await vi.waitFor(() => expect(locks.held.size).toBe(0));
  });
});

describe("a launch that fails and whose cancel the platform accepted", () => {
  it("ends what the tab held for the run and marks it: a late launch block starts nothing", async () => {
    jobs.Balady_License = null; // the session below has no job: the card may launch again
    lib.startRobotSession(7, launch());
    robot.relaunchRobotRun.mockResolvedValue(started(7));
    robotJs.launchWithRobotJs.mockResolvedValue("failed");
    await expect(lib.launchRunFromCard(7)).resolves.toBe("robot.launchError.failed");
    expect(lib.getRobotSession()).toBeNull();
    robotJs.launchWithRobotJs.mockClear();
    await expect(lib.launchStartedRun(started(7))).resolves.toBeNull();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
  });

  it("stops the job the tab started for the run, whichever run holds the session", async () => {
    await sevenThenEight();
    // Past the card's own guard (a block from «تشغيل الروبوت» that was on its way): Robot JS is busy.
    robotJs.launchWithRobotJs.mockResolvedValue("busy");
    await expect(lib.launchStartedRun(started(7))).resolves.toBe("robot.launchError.busy");
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledWith("Balady_License");
    expect(lib.getRobotSession()?.runId).toBe(8);
  });

  it("never stops another run's job of the same process: the cancelled run had none", async () => {
    await lib.launchStartedRun(started(7));
    robotJs.launchWithRobotJs.mockResolvedValue("busy"); // run 7's job holds the process
    await expect(lib.launchStartedRun(started(9))).resolves.toBe("robot.launchError.busy");
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(9);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(lib.getRobotSession()?.runId).toBe(7);
    expect(lib.followsJobOf(7)).toBe(true);
  });

  it("marks and stops nothing when the platform refused the cancel", async () => {
    await sevenThenEight();
    robotJs.launchWithRobotJs.mockResolvedValue("busy");
    robot.cancelRobotRun.mockRejectedValue(new Error("409"));
    await expect(lib.launchStartedRun(started(7))).resolves.toBe("robot.launchErrorNotCancelled.busy");
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
  });
});

describe("what the tab remembers does not grow", () => {
  it("keeps the newest cancel marks only, and they still hold a late launch block back", async () => {
    const last = lib.CANCELLED_KEPT + 1;
    for (let runId = 1; runId <= last; runId += 1) await lib.cancelRunFromCard(runId);
    robotJs.launchWithRobotJs.mockClear();
    await lib.launchStartedRun(started(last));
    await lib.launchStartedRun(started(2));
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(lib.getRobotSession()).toBeNull();
    // The one mark beyond the bound is gone: run 1 was cancelled long before.
    await lib.launchStartedRun(started(1));
    expect(robotJs.launchWithRobotJs).toHaveBeenCalledTimes(1);
  });

  it("keeps the mark of a run whose launch is still on its way, however many cancels follow", async () => {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const starting = lib.launchStartedRun(started(1));
    await vi.advanceTimersByTimeAsync(0);
    for (let runId = 1; runId <= lib.CANCELLED_KEPT + 5; runId += 1) await lib.cancelRunFromCard(runId);
    answer("started");
    await starting;
    // Run 1's mark is older than the bound, and still there: no session, and its job is stopped.
    expect(lib.getRobotSession()).toBeNull();
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledWith("Balady_License");
  });

  it("counts a run cancelled twice as the newest mark", async () => {
    await lib.cancelRunFromCard(1);
    for (let runId = 2; runId <= lib.CANCELLED_KEPT; runId += 1) await lib.cancelRunFromCard(runId);
    await lib.cancelRunFromCard(1);
    await lib.cancelRunFromCard(lib.CANCELLED_KEPT + 1);
    robotJs.launchWithRobotJs.mockClear();
    await lib.launchStartedRun(started(1));
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
  });

  it("forgets a run's job as soon as it ended, without waiting for the next launch", async () => {
    await sevenThenEight();
    expect(recorded()).toEqual([7, 8]);
    jobEnded("Balady_License");
    expect(lib.followsJobOf(7)).toBe(false);
    expect(lib.followsJobOf(8)).toBe(true);
    expect(recorded()).toEqual([8]);
    jobEnded("Masar_Clearance");
    expect(recorded()).toEqual([]);
  });

  it("never stops a later job of the same process for a run whose job ended", async () => {
    await sevenThenEight();
    jobEnded("Balady_License");
    jobs.Balady_License = { job: "someone else's" };
    await lib.cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
  });

  it("keeps a run whose job still runs when another job ends: its cancel still stops it", async () => {
    await sevenThenEight();
    jobEnded("Masar_Clearance");
    expect(lib.followsJobOf(7)).toBe(true);
    await lib.cancelRunFromCard(7);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledWith("Balady_License");
  });

  it("keeps a stop already being asked going when the job list is pruned", async () => {
    await sevenThenEight();
    robotJs.stopCurrentProcess.mockResolvedValue(false);
    await lib.cancelRunFromCard(7);
    jobEnded("Masar_Clearance"); // an unrelated job ends between two attempts
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(lib.CANCELLED_STOP_ATTEMPTS);
  });
});
