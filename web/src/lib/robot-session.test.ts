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
  hasRunningProcess: vi.fn(),
  runningJobOf: vi.fn(),
}));
vi.mock("./robot-js", () => robotJs);

import { cancelRunFromCard, launchRunFromCard, launchStartedRun } from "./robot-launch";
import { getRobotSession, startRobotSession, stopRobotSession, subscribeRobotSession } from "./robot-session";
import type { RobotLaunch, RobotRunStarted } from "@/types";

const listeners = new Map<string, () => void>();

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

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("window", {
    addEventListener: (type: string, fn: () => void) => listeners.set(type, fn),
    removeEventListener: (type: string) => listeners.delete(type),
  });
  robot.sendHeartbeat.mockResolvedValue("ok");
  robot.cancelRobotRun.mockResolvedValue(undefined);
  robotJs.hasRunningProcess.mockReturnValue(true);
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

  it("stops the process and the heartbeats of a run this tab launched, after the cancel", async () => {
    await launchStartedRun(uipath());
    await expect(cancelRunFromCard(7)).resolves.toBe(true);
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(7);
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
    await expect(cancelRunFromCard(8)).resolves.toBeNull();
    expect(robot.cancelRobotRun).toHaveBeenCalledWith(8);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(7);
  });

  it("calls no Robot JS stop for a mock run", async () => {
    await launchStartedRun(started());
    await expect(cancelRunFromCard(7)).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
  });

  it("keeps the cancel and answers false when the robot does not take the stop", async () => {
    await launchStartedRun(uipath());
    robotJs.stopCurrentProcess.mockRejectedValueOnce(new Error("x"));
    await expect(cancelRunFromCard(7)).resolves.toBe(false);
    await launchStartedRun(uipath());
    robotJs.stopCurrentProcess.mockResolvedValueOnce(false);
    await expect(cancelRunFromCard(7)).resolves.toBe(false);
    expect(getRobotSession()).toBeNull();
  });

  it("still stops the process when the session ended by itself while the cancel was sent", async () => {
    await launchStartedRun(uipath());
    robot.cancelRobotRun.mockImplementationOnce(async () => stopRobotSession()); // its heartbeat saw the cancel
    await expect(cancelRunFromCard(7)).resolves.toBe(true);
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
  });

  it("leaves another run launched here while the cancel was sent: its session and its process", async () => {
    await launchStartedRun(uipath());
    robot.cancelRobotRun.mockImplementationOnce(async () => {
      await launchStartedRun(started({ run_id: 8, launch: launch({ provider: "uipath" }) }));
    });
    await expect(cancelRunFromCard(7)).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()?.runId).toBe(8);
  });
});

describe("a run cancelled while Robot JS is still starting it", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });
  /** A start that answers when the test says. */
  function slowStart(): (outcome: string) => void {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    return (outcome) => answer(outcome);
  }
  beforeEach(() => void robotJs.stopCurrentProcess.mockResolvedValue(true));

  it("opens no session and stops the process once the start answers", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    await expect(cancelRunFromCard(7)).resolves.toBeNull(); // nothing to stop yet
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    answer("started");
    await expect(launched).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess.mock.calls).toEqual([["Balady_License"]]);
    expect(getRobotSession()).toBeNull();
    expect(robot.sendHeartbeat).not.toHaveBeenCalled();
  });

  it("says so when the robot does not take that stop", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    await cancelRunFromCard(7);
    robotJs.stopCurrentProcess.mockResolvedValueOnce(false);
    answer("started");
    await expect(launched).resolves.toBe("robot.cancelStopUnsure");
    expect(getRobotSession()).toBeNull();
  });

  it("stops nothing and cancels nothing again when the start fails after the cancel", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    await cancelRunFromCard(7);
    answer("failed");
    await expect(launched).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).toHaveBeenCalledTimes(1);
  });

  it("starts the session as usual when the cancel was refused", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    robot.cancelRobotRun.mockRejectedValueOnce(new Error("مرفوض"));
    await expect(cancelRunFromCard(7)).rejects.toThrow("مرفوض");
    answer("started");
    await expect(launched).resolves.toBeNull();
    expect(getRobotSession()?.runId).toBe(7);
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
  });

  it("stops the session and the process when the start answered while the cancel was sent", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    robot.cancelRobotRun.mockImplementationOnce(async () => {
      answer("started");
      await launched; // the session exists before the cancel comes back
    });
    await expect(cancelRunFromCard(7)).resolves.toBe(true);
    expect(getRobotSession()).toBeNull();
    expect(robotJs.stopCurrentProcess).toHaveBeenCalledTimes(1);
  });

  it("forgets the mark: the same run launched again later gets its session", async () => {
    const answer = slowStart();
    const launched = launchStartedRun(uipath());
    await cancelRunFromCard(7);
    answer("started");
    await launched;
    robotJs.launchWithRobotJs.mockResolvedValue("started");
    await launchStartedRun(uipath());
    expect(getRobotSession()?.runId).toBe(7);
  });
});

describe("a stop Robot JS does not answer, or has nothing to stop", () => {
  const uipath = (): RobotRunStarted => started({ launch: launch({ provider: "uipath" }) });
  const never = (): Promise<boolean> => new Promise(() => undefined);
  beforeEach(() => void robotJs.launchWithRobotJs.mockResolvedValue("started"));

  it("gives the card its answer after the time limit: the stop counts as not taken", async () => {
    await launchStartedRun(uipath());
    robotJs.stopCurrentProcess.mockImplementationOnce(never); // e.g. the consent prompt is open
    const settled = vi.fn();
    void cancelRunFromCard(7).then(settled);
    await vi.advanceTimersByTimeAsync(19_999);
    expect(settled).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(settled).toHaveBeenCalledWith(false);
    expect(getRobotSession()).toBeNull();
  });

  it("gives the launch its answer after the time limit when the run was cancelled while starting", async () => {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const settled = vi.fn();
    void launchStartedRun(uipath()).then(settled);
    await cancelRunFromCard(7);
    robotJs.stopCurrentProcess.mockImplementationOnce(never);
    answer("started");
    await vi.advanceTimersByTimeAsync(20_000);
    expect(settled).toHaveBeenCalledWith("robot.cancelStopUnsure");
  });

  it("asks for no stop and shows no message when the job had already ended by itself", async () => {
    await launchStartedRun(uipath());
    robotJs.hasRunningProcess.mockReturnValue(false);
    await expect(cancelRunFromCard(7)).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
  });

  it("shows no message for a run cancelled while starting whose job ended before the start answered", async () => {
    let answer: (outcome: string) => void = () => undefined;
    robotJs.launchWithRobotJs.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const first = launchStartedRun(uipath());
    await cancelRunFromCard(7);
    robotJs.hasRunningProcess.mockReturnValue(false); // started and already over
    answer("started");
    await expect(first).resolves.toBeNull();
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(getRobotSession()).toBeNull();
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
