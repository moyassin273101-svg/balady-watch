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

import type { RobotLaunch, RobotRunStarted } from "@/types";

type Launch = typeof import("./robot-launch");
type Session = typeof import("./robot-session");
// Fresh modules for each test: the launch module remembers the runs cancelled from the tab.
let cancelRunFromCard: Launch["cancelRunFromCard"];
let launchRunFromCard: Launch["launchRunFromCard"];
let launchStartedRun: Launch["launchStartedRun"];
let getRobotSession: Session["getRobotSession"];
let getStopUnsureRun: Session["getStopUnsureRun"];
let startRobotSession: Session["startRobotSession"];
let stopRobotSession: Session["stopRobotSession"];
let subscribeRobotSession: Session["subscribeRobotSession"];

const listeners = new Map<string, () => void>();
/** The job Robot JS holds for the process, as lib/robot-js.ts would say it. */
const JOB = { job: 1 };
/** Longer than every attempt to stop a cancelled run's job. */
const ALL_ATTEMPTS_MS = 5 * 60_000;

function launch(overrides: Partial<RobotLaunch> = {}): RobotLaunch {
  return {
    provider: "mock",
    mode: "attended",
    process_name: "Balady_License",
    launch_token: "tok",
    heartbeat_seconds: 15,
    input_arguments: { in_BW_Input: "{}" },
    ...overrides,
  };
}

function started(overrides: Partial<RobotRunStarted> = {}): RobotRunStarted {
  return { run_id: 7, status: "ready", queue_position: null, start_before: null, launch: launch(), ...overrides };
}

beforeEach(async () => {
  vi.resetModules();
  ({ cancelRunFromCard, launchRunFromCard, launchStartedRun } = await import("./robot-launch"));
  ({ getRobotSession, getStopUnsureRun, startRobotSession, stopRobotSession, subscribeRobotSession } = await import(
    "./robot-session"
  ));
  vi.useFakeTimers();
  vi.stubGlobal("window", {
    addEventListener: (type: string, fn: () => void) => listeners.set(type, fn),
    removeEventListener: (type: string) => listeners.delete(type),
  });
  vi.stubGlobal("navigator", {}); // no Web Locks here (the tabs' locks: robot-process-lock.test.ts)
  robot.sendHeartbeat.mockResolvedValue("ok");
  robot.cancelRobotRun.mockResolvedValue(undefined);
  robotJs.runningJobOf.mockReturnValue(JOB);
});

afterEach(() => {
  stopRobotSession();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
  listeners.clear();
});

describe("robot session", () => {
  it("sends a heartbeat every heartbeat_seconds", async () => {
    startRobotSession(7, launch({ heartbeat_seconds: 15 }));
    await vi.advanceTimersByTimeAsync(14_999);
    expect(robot.sendHeartbeat).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(robot.sendHeartbeat).toHaveBeenCalledWith(7);
    await vi.advanceTimersByTimeAsync(15_000);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(2);
  });

  it("falls back to 15 s when the launch block gives no period", async () => {
    startRobotSession(7, launch({ heartbeat_seconds: 0 }));
    await vi.advanceTimersByTimeAsync(15_000);
    expect(robot.sendHeartbeat).toHaveBeenCalledOnce();
  });

  it("stops when the server says the run is no longer active", async () => {
    robot.sendHeartbeat.mockResolvedValue("stopped");
    startRobotSession(7, launch());
    await vi.advanceTimersByTimeAsync(15_000);
    expect(getRobotSession()).toBeNull();
    expect(listeners.has("pagehide")).toBe(false);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(robot.sendHeartbeat).toHaveBeenCalledOnce();
  });

  it("keeps beating through network errors", async () => {
    robot.sendHeartbeat.mockResolvedValue("error");
    startRobotSession(7, launch());
    await vi.advanceTimersByTimeAsync(30_000);
    expect(getRobotSession()?.runId).toBe(7);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(2);
  });

  it("beacons /abandon with the launch token on pagehide", () => {
    startRobotSession(7, launch({ launch_token: "secret" }));
    listeners.get("pagehide")?.();
    expect(robot.abandonRun).toHaveBeenCalledWith(7, "secret");
  });

  it("notifies subscribers on start and stop", () => {
    const listener = vi.fn();
    const unsubscribe = subscribeRobotSession(listener);
    startRobotSession(7, launch());
    stopRobotSession();
    unsubscribe();
    expect(listener).toHaveBeenCalledTimes(2);
  });
});

describe("launchStartedRun", () => {
  it("does nothing for a queued run", async () => {
    await expect(launchStartedRun(started({ status: "queued", launch: null }))).resolves.toBeNull();
    expect(getRobotSession()).toBeNull();
  });

  it("starts heartbeats for a ready mock run without Robot JS", async () => {
    await expect(launchStartedRun(started())).resolves.toBeNull();
    expect(getRobotSession()).toMatchObject({ runId: 7, launchToken: "tok" });
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
  });

  it("cancels a uipath run when Robot JS is missing", async () => {
    robotJs.launchWithRobotJs.mockResolvedValue("missing");
    await expect(launchStartedRun(started({ launch: launch({ provider: "uipath" }) }))).resolves.toBe(
      "robot.launchError.missing",
    );
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
    expect(getRobotSession()).toBeNull();
  });

  it("starts heartbeats once Robot JS started the uipath process", async () => {
    robotJs.launchWithRobotJs.mockResolvedValue("started");
    await expect(launchStartedRun(started({ launch: launch({ provider: "uipath" }) }))).resolves.toBeNull();
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it.each(["processMissing", "failed"] as const)("cancels the run when Robot JS answers %s", async (outcome) => {
    robotJs.launchWithRobotJs.mockResolvedValue(outcome);
    await expect(launchStartedRun(started({ launch: launch({ provider: "uipath" }) }))).resolves.toBe(
      `robot.launchError.${outcome}`,
    );
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
  });

  it("does not call Robot JS for a mock run", async () => {
    await launchStartedRun(started());
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
  });
});

describe("cancelRunFromCard", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });
  beforeEach(() => {
    robotJs.launchWithRobotJs.mockResolvedValue("started");
    robotJs.stopCurrentProcess.mockResolvedValue(true);
  });

  it("stops the process of a run this tab launched after the cancel, then ends its session", async () => {
    await launchStartedRun(uipath());
    await expect(cancelRunFromCard(7)).resolves.toBeUndefined();
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.stopCurrentProcess.mock.calls).toEqual([["Balady_License"]]);
    expect(getRobotSession()).toBeNull();
  });

  it("stops nothing when the cancel is refused", async () => {
    await launchStartedRun(uipath());
    robot.cancelRobotRun.mockRejectedValueOnce(new Error("مرفوض"));
    await expect(cancelRunFromCard(7)).rejects.toThrow("مرفوض");
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it("only cancels a run this tab did not launch", async () => {
    await launchStartedRun(uipath());
    await cancelRunFromCard(8);
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(8);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it("calls no Robot JS stop for a mock run", async () => {
    await launchStartedRun(started());
    await cancelRunFromCard(7);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
  });

  it("does not make the card wait for the robot: the stop goes on, and the run says so if it is never taken", async () => {
    await launchStartedRun(uipath());
    robotJs.stopCurrentProcess.mockImplementation(() => new Promise(() => undefined)); // e.g. the consent prompt
    await expect(cancelRunFromCard(7)).resolves.toBeUndefined();
    expect(getRobotSession()?.runId).toBe(7); // kept until the stop is confirmed or given up
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(getStopUnsureRun()).toBe(7);
    expect(getRobotSession()).toBeNull();
  });

  it("stops by job: nothing is asked when the session's job has ended and another job of the process runs", async () => {
    await launchStartedRun(uipath());
    robotJs.runningJobOf.mockReturnValue({ job: 2 }); // e.g. the robot console of this tab started it
    await cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
    expect(getStopUnsureRun()).toBeNull();
  });

  it("still stops its own job when another run was launched here while the cancel was sent, and leaves that run", async () => {
    await launchStartedRun(uipath());
    robot.cancelRobotRun.mockImplementationOnce(async () => {
      // Run 8, another process, takes the tab's session before run 7's cancel is answered.
      await launchStartedRun(started({ run_id: 8, launch: launch({ provider: "uipath", process_name: "Other" }) }));
    });
    await cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess.mock.calls).toEqual([["Balady_License"]]); // run 7's, once
    expect(getRobotSession()?.runId).toBe(8);
    expect(robot.sendHeartbeat).toHaveBeenCalledWith(8);
    expect(robot.sendHeartbeat).not.toHaveBeenCalledWith(7);
  });

  it("asks nothing of a run that never had a session here when another run holds it", async () => {
    await launchStartedRun(started({ run_id: 8, launch: launch({ provider: "uipath" }) }));
    await cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(8);
  });
});

describe("a run cancelled while Robot JS is still starting it", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });
  /** A start that answers when the test says. */
  /** Launch run 7 and wait until Robot JS was asked to start it: it answers with `answer`. */
  async function slowLaunch(): Promise<{ answer: (outcome: string) => void; launched: Promise<string | null> }> {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const launched = launchStartedRun(uipath());
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.launchWithRobotJs).toHaveBeenCalledTimes(1);
    return { answer, launched };
  }
  beforeEach(() => void robotJs.stopCurrentProcess.mockResolvedValue(true));

  it("stops the process once the start answers, and leaves no session behind", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7); // nothing to stop yet
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    answer("started");
    await expect(launched).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.stopCurrentProcess.mock.calls).toEqual([["Balady_License"]]);
    expect(getRobotSession()).toBeNull();
    expect(robot.sendHeartbeat).not.toHaveBeenCalled();
  });

  it("leaves the session of another run launched here meanwhile", async () => {
    const { answer, launched } = await slowLaunch();
    await launchStartedRun(started({ run_id: 8 })); // a mock run, launched while run 7 is starting
    await cancelRunFromCard(7);
    answer("started");
    await expect(launched).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
    expect(getRobotSession()?.runId).toBe(8);
  });

  it("asks again, then says so on the run, when the robot does not take that stop", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7);
    robotJs.stopCurrentProcess.mockResolvedValue(false);
    answer("started");
    await expect(launched).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(3);
    expect(getStopUnsureRun()).toBe(7);
    expect(getRobotSession()).toBeNull();
  });

  it("tells the card's subscribers of that message, with no session to carry it", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7);
    robotJs.stopCurrentProcess.mockResolvedValue(false);
    const seen: (number | null)[] = []; // what useRobotStopUnsure reads at each notification
    subscribeRobotSession(() => seen.push(getStopUnsureRun()));
    answer("started");
    await launched;
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(3);
    expect(seen).toEqual([7]); // one notification, after the last refusal; no session started or ended
    expect(getRobotSession()).toBeNull();
  });

  it("never asks a later job of the process: the first stop is refused, the job ends and another starts before the retry", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7);
    robotJs.stopCurrentProcess.mockResolvedValue(false);
    answer("started");
    await launched;
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1); // refused
    robotJs.runningJobOf.mockReturnValue({ job: 2 }); // run 7's job is over; the name now holds another job
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
    expect(getStopUnsureRun()).toBeNull();
  });

  it("stops nothing and cancels nothing again when the start fails after the cancel", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7);
    answer("failed");
    await expect(launched).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).toHaveBeenCalledTimes(1);
    expect(getRobotSession()).toBeNull();
  });

  it("starts the session as usual when the cancel was refused", async () => {
    const { answer, launched } = await slowLaunch();
    robot.cancelRobotRun.mockRejectedValueOnce(new Error("مرفوض"));
    await expect(cancelRunFromCard(7)).rejects.toThrow("مرفوض");
    answer("started");
    await expect(launched).resolves.toBeNull();
    expect(getRobotSession()?.runId).toBe(7);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
  });

  it("is one stop when the start answered while the cancel was sent", async () => {
    const { answer, launched } = await slowLaunch();
    robot.cancelRobotRun.mockImplementationOnce(async () => {
      answer("started");
      await launched; // the session exists before the cancel comes back
    });
    await cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(0);
    expect(getRobotSession()).toBeNull();
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
  });

  it("asks for no stop when the job ended before the start answered", async () => {
    const { answer, launched } = await slowLaunch();
    await cancelRunFromCard(7);
    robotJs.runningJobOf.mockReturnValue(null); // started and already over
    answer("started");
    await expect(launched).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(ALL_ATTEMPTS_MS);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
    expect(getStopUnsureRun()).toBeNull();
  });
});

describe("a run cancelled from this tab before its launch block arrives", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });
  beforeEach(() => void robotJs.launchWithRobotJs.mockResolvedValue("started"));

  it("starts no job when the card's launch request is answered after the cancel", async () => {
    let respond: (run: RobotRunStarted) => void = () => undefined;
    robot.relaunchRobotRun.mockReturnValueOnce(new Promise((resolve) => (respond = resolve)));
    const launched = launchRunFromCard(7); // the launch request is on its way
    await cancelRunFromCard(7); // cancelled from another card of this tab: answered first
    respond(uipath()); // the platform had issued the launch block before the cancel
    await expect(launched).resolves.toBeNull();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
    expect(robot.cancelRobotRun).toHaveBeenCalledTimes(1);
  });

  it("starts no job and no heartbeats for a run button's answer that arrives after the cancel, uipath or mock", async () => {
    await cancelRunFromCard(7);
    await expect(launchStartedRun(uipath())).resolves.toBeNull();
    await expect(launchStartedRun(started())).resolves.toBeNull();
    expect(robotJs.launchWithRobotJs).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
  });

  it("still launches a run whose cancel was refused, and another run", async () => {
    robot.cancelRobotRun.mockRejectedValueOnce(new Error("مرفوض"));
    await expect(cancelRunFromCard(7)).rejects.toThrow("مرفوض");
    await launchStartedRun(uipath());
    expect(getRobotSession()?.runId).toBe(7);
    await cancelRunFromCard(9);
    await launchStartedRun(started({ run_id: 8, launch: launch({ provider: "uipath" }) }));
    expect(getRobotSession()?.runId).toBe(8);
  });
});

describe("a launch turned away", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });

  it("sends no second launch request for a run this tab is already launching", async () => {
    let respond: (run: RobotRunStarted) => void = () => undefined;
    let answer: (outcome: string) => void = () => undefined;
    robot.relaunchRobotRun.mockReturnValueOnce(new Promise((resolve) => (respond = resolve)));
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const first = launchRunFromCard(7);
    // While the request is on its way, and again while Robot JS is starting the job:
    await expect(launchRunFromCard(7)).resolves.toBe("robot.launchError.alreadyStarting");
    respond(uipath());
    await vi.waitFor(() => expect(robotJs.launchWithRobotJs).toHaveBeenCalledTimes(1));
    await expect(launchRunFromCard(7)).resolves.toBe("robot.launchError.alreadyStarting");
    expect(robot.relaunchRobotRun).toHaveBeenCalledTimes(1); // the run's tokens were issued once
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    answer("started");
    await expect(first).resolves.toBeNull();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it("launches the run again once the first launch is over, also after a refused request", async () => {
    robot.relaunchRobotRun.mockRejectedValueOnce(new Error("refused")).mockResolvedValue(uipath());
    robotJs.launchWithRobotJs.mockResolvedValue("started");
    await expect(launchRunFromCard(7)).rejects.toThrow("refused");
    await expect(launchRunFromCard(7)).resolves.toBeNull();
    expect(robot.relaunchRobotRun).toHaveBeenCalledTimes(2);
  });

  it("changes nothing when the same run is launched again before its start answered", async () => {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const first = launchStartedRun(uipath());
    await expect(launchStartedRun(uipath())).resolves.toBe("robot.launchError.alreadyStarting");
    expect(robotJs.launchWithRobotJs).toHaveBeenCalledTimes(1);
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    answer("started");
    await expect(first).resolves.toBeNull();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it("still stops a run cancelled while starting, after a second launch of it was turned away", async () => {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    robotJs.stopCurrentProcess.mockResolvedValue(true);
    const first = launchStartedRun(uipath());
    await launchStartedRun(uipath());
    await cancelRunFromCard(7);
    answer("started");
    await expect(first).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
    expect(getRobotSession()).toBeNull();
  });

  it("cancels the run and says why when the same process is still starting or stopping here", async () => {
    robotJs.launchWithRobotJs.mockResolvedValue("busy");
    await expect(launchStartedRun(uipath())).resolves.toBe("robot.launchError.busy");
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
    expect(getRobotSession()).toBeNull();
  });

  it.each(["busy", "missing", "processMissing", "failed"])(
    "does not say the run was cancelled when the cancel after a %s start is refused or lost",
    async (outcome) => {
      robotJs.launchWithRobotJs.mockResolvedValue(outcome);
      robot.cancelRobotRun.mockRejectedValue(new Error("network"));
      await expect(launchStartedRun(uipath())).resolves.toBe(`robot.launchErrorNotCancelled.${outcome}`);
      expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
      expect(getRobotSession()).toBeNull();
    },
  );
});
