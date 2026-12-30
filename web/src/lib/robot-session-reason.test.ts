import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RobotLaunch, RobotRunStarted } from "@/types";

/**
 * Why a run this tab launched is over (the heartbeat's 409 `code`, #172), with the real
 * lib/robot-js.ts over a fake UiPathRobot: what reaches the robot is what is counted.
 */
const robot = vi.hoisted(() => ({
  sendHeartbeat: vi.fn(),
  abandonRun: vi.fn(),
  cancelRobotRun: vi.fn(),
  relaunchRobotRun: vi.fn(),
}));
vi.mock("./robot", () => robot);
const sdk = vi.hoisted(() => ({
  settings: { disableTelemetry: false },
  on: vi.fn(),
  init: vi.fn(),
  getProcesses: vi.fn(),
  createJob: vi.fn((id: string) => ({ id })),
  startJob: vi.fn(),
  stopProcess: vi.fn(),
}));
vi.mock("@uipath/robot", () => ({ UiPathRobot: sdk }));

const PROCESS = { id: "p1", name: "Balady_License" };
const BEAT_MS = 15_000;

function started(provider: RobotLaunch["provider"] = "uipath"): RobotRunStarted {
  const launch: RobotLaunch = {
    provider,
    mode: "attended",
    process_name: PROCESS.name,
    launch_token: "tok",
    heartbeat_seconds: 15,
    input_arguments: { in_BW_Input: "{}" },
  };
  return { run_id: 7, status: "ready", queue_position: null, start_before: null, launch };
}

/** Fresh modules (no job left from another test), with run 7 launched from this tab. */
async function launched(provider: RobotLaunch["provider"] = "uipath") {
  vi.resetModules();
  const launchLib = await import("./robot-launch");
  const session = await import("./robot-session");
  let endJob: () => void = () => undefined;
  sdk.startJob.mockReturnValue(new Promise<void>((resolve) => (endJob = resolve)));
  await expect(launchLib.launchStartedRun(started(provider))).resolves.toBeNull();
  expect(session.getRobotSession()?.runId).toBe(7);
  return { ...launchLib, ...session, endJob };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
  vi.stubGlobal("window", { addEventListener: vi.fn(), removeEventListener: vi.fn() });
  // No Web Locks here: the per-tab rule alone (the tabs' lock: robot-process-lock.test.ts).
  vi.stubGlobal("navigator", {});
  sdk.getProcesses.mockResolvedValue([PROCESS]);
  sdk.stopProcess.mockResolvedValue(undefined);
  robot.sendHeartbeat.mockResolvedValue("ok");
  robot.cancelRobotRun.mockResolvedValue(undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("the heartbeat says the run was cancelled (409 run_cancelled)", () => {
  it("stops the run's process on this device once, and the heartbeats", async () => {
    const tab = await launched();
    robot.sendHeartbeat.mockResolvedValue("cancelled"); // e.g. a manager, from another browser
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(sdk.stopProcess).toHaveBeenCalledWith(PROCESS);
    expect(tab.getRobotSession()).toBeNull();
    await vi.advanceTimersByTimeAsync(4 * BEAT_MS);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(1);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("asks the robot once when the card's own cancel and the heartbeat both see it", async () => {
    const tab = await launched();
    let accept: () => void = () => undefined;
    robot.cancelRobotRun.mockReturnValueOnce(new Promise<void>((resolve) => (accept = resolve)));
    const fromCard = tab.cancelRunFromCard(7);
    robot.sendHeartbeat.mockResolvedValue("cancelled"); // the beat learns it before the card's answer
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    accept();
    await expect(fromCard).resolves.toBeUndefined(); // the card's cancel joins the stop already sent
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("says so on the run after the card's own cancel when the robot refuses every stop, until the job ends", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    await expect(tab.cancelRunFromCard(7)).resolves.toBeUndefined(); // the action is over at once
    expect(tab.getStopUnsureRun()).toBeNull();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(tab.CANCELLED_STOP_ATTEMPTS);
    expect(tab.getStopUnsureRun()).toBe(7); // what the card shows as robot.cancelStopUnsure
    expect(tab.getRobotSession()).toBeNull();
    tab.endJob();
    await vi.advanceTimersByTimeAsync(0);
    expect(tab.getStopUnsureRun()).toBeNull();
  });

  it("asks for no stop when the job had already ended by itself", async () => {
    const tab = await launched();
    tab.endJob();
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(tab.getRobotSession()).toBeNull();
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });

  it("keeps the session and its heartbeats while a stop is never answered, then says so and ends", async () => {
    const tab = await launched();
    const heard = vi.fn();
    tab.subscribeRobotSession(heard);
    sdk.stopProcess.mockReturnValue(new Promise(() => undefined)); // e.g. the consent prompt
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS + 20_000); // the first attempt got no answer in time
    expect(tab.getRobotSession()?.runId).toBe(7);
    expect(tab.getStopUnsureRun()).toBeNull(); // still trying
    await vi.advanceTimersByTimeAsync(2 * BEAT_MS);
    expect(tab.getRobotSession()?.runId).toBe(7);
    expect(robot.sendHeartbeat.mock.calls.length).toBeGreaterThan(2); // the heartbeats go on meanwhile
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(tab.getStopUnsureRun()).toBe(7);
    expect(tab.getRobotSession()).toBeNull();
    expect(heard).toHaveBeenCalledTimes(2); // the card is told the stop is unsure; then the session ended
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1); // one request, still unanswered
    const beats = robot.sendHeartbeat.mock.calls.length;
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(beats); // none after the session ended
  });

  it("ends the session once the robot takes the stop, with one stop however many heartbeats saw the cancel", async () => {
    const tab = await launched();
    const ended = vi.fn(() => tab.getRobotSession());
    tab.subscribeRobotSession(ended);
    let take: () => void = () => undefined;
    sdk.stopProcess.mockReturnValue(new Promise<void>((resolve) => (take = resolve)));
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(tab.getRobotSession()?.runId).toBe(7); // asked, not yet confirmed: the session stays
    await vi.advanceTimersByTimeAsync(BEAT_MS); // a second heartbeat says cancelled again
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(ended).not.toHaveBeenCalled();
    take();
    await vi.advanceTimersByTimeAsync(0);
    expect(tab.getRobotSession()).toBeNull();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(ended).toHaveBeenCalledTimes(1); // ended once
    expect(ended).toHaveReturnedWith(null);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(tab.getStopUnsureRun()).toBeNull();
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(2);
  });

  it("asks again when the robot refuses the stop, and says nothing once it takes it", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValueOnce(new Error("refused")).mockResolvedValue(undefined);
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(tab.getRobotSession()?.runId).toBe(7); // refused: the session waits for the next attempt
    await vi.advanceTimersByTimeAsync(BEAT_MS); // the next attempt, a heartbeat period later
    expect(sdk.stopProcess).toHaveBeenCalledTimes(2);
    expect(tab.getRobotSession()).toBeNull();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(2);
    expect(tab.getStopUnsureRun()).toBeNull();
  });

  it("stops asking after three refusals and says so; the next launch here clears the message", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(tab.CANCELLED_STOP_ATTEMPTS);
    expect(tab.getStopUnsureRun()).toBe(7);
    tab.startRobotSession(8, started("mock").launch as RobotLaunch);
    expect(tab.getStopUnsureRun()).toBeNull();
    tab.stopRobotSession();
  });

  it("never stops a later run's job of the same process: the job ended and run 8 started between two attempts", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValueOnce(new Error("refused")).mockResolvedValue(undefined);
    robot.sendHeartbeat.mockResolvedValueOnce("cancelled").mockResolvedValue("ok");
    await vi.advanceTimersByTimeAsync(BEAT_MS); // run 7: cancelled, first stop refused
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    tab.endJob(); // run 7's job ends by itself while the tab waits to ask again
    await vi.advanceTimersByTimeAsync(0);
    sdk.startJob.mockReturnValue(new Promise(() => undefined));
    await expect(tab.launchStartedRun({ ...started(), run_id: 8 })).resolves.toBeNull();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1); // nothing reached run 8's job
    expect(tab.getRobotSession()?.runId).toBe(8);
    expect(tab.getStopUnsureRun()).toBeNull();
    tab.stopRobotSession();
  });

  it("does not bring the message back after a later launch here cleared it", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    robot.sendHeartbeat.mockResolvedValueOnce("cancelled").mockResolvedValue("ok");
    await vi.advanceTimersByTimeAsync(BEAT_MS); // run 7's stop is still being asked
    tab.startRobotSession(8, started("mock").launch as RobotLaunch);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(tab.CANCELLED_STOP_ATTEMPTS); // the job itself is still asked
    expect(tab.getStopUnsureRun()).toBeNull();
    tab.stopRobotSession();
  });

  it("leaves a job the robot console of this tab started for the same process: the session's own job is over", async () => {
    const tab = await launched();
    const robotJs = await import("./robot-js");
    tab.endJob(); // run 7's job ended, the platform has not heard: the session still beats
    await vi.advanceTimersByTimeAsync(0);
    sdk.startJob.mockReturnValue(new Promise(() => undefined));
    const other = { ...started().launch } as RobotLaunch; // e.g. a run the console reserved
    await expect(robotJs.startWithRobotJs(other)).resolves.toMatchObject({ outcome: "started" });
    expect(tab.getRobotSession()?.runId).toBe(7);
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(tab.getRobotSession()).toBeNull();
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    expect(tab.getStopUnsureRun()).toBeNull();
  });

  it("takes the message away when the robot takes the stop late and the job ends", async () => {
    const tab = await launched();
    let take: () => void = () => undefined;
    sdk.stopProcess.mockReturnValue(new Promise<void>((resolve) => (take = resolve))); // the consent prompt
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(tab.getStopUnsureRun()).toBe(7);
    const heard = vi.fn(() => tab.getStopUnsureRun());
    tab.subscribeRobotSession(heard);
    take(); // the user answers the prompt at last
    tab.endJob();
    await vi.advanceTimersByTimeAsync(0);
    expect(tab.getStopUnsureRun()).toBeNull();
    expect(heard).toHaveBeenCalledTimes(1); // told when the job ended: the card reads again, with no other render
    expect(heard).toHaveReturnedWith(null);
  });

  it("ignores a late answer about the previous run: the run launched since keeps its session and its job", async () => {
    const tab = await launched();
    const robotJs = await import("./robot-js");
    let answer: (outcome: string) => void = () => undefined;
    robot.sendHeartbeat.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    await vi.advanceTimersByTimeAsync(BEAT_MS); // run 7's heartbeat is on its way
    tab.endJob();
    await vi.advanceTimersByTimeAsync(0);
    sdk.startJob.mockReturnValue(new Promise(() => undefined));
    await expect(tab.launchStartedRun({ ...started(), run_id: 8 })).resolves.toBeNull();
    const job8 = robotJs.runningJobOf(PROCESS.name);
    answer("cancelled"); // run 7 was cancelled: answered only now
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    expect(tab.getRobotSession()?.runId).toBe(8);
    expect(job8).not.toBeNull();
    expect(robotJs.runningJobOf(PROCESS.name)).toBe(job8); // run 8's job still runs
    expect(tab.getStopUnsureRun()).toBeNull();
    expect(robot.sendHeartbeat).toHaveBeenCalledWith(8); // and run 8 is still kept alive
    tab.stopRobotSession();
  });

  it("keeps run 7's message when another job this tab started ends, and drops it when run 7's own job ends", async () => {
    const tab = await launched();
    const robotJs = await import("./robot-js");
    const other = { id: "p2", name: "Other" };
    sdk.getProcesses.mockResolvedValue([PROCESS, other]);
    let endOther: () => void = () => undefined;
    sdk.startJob.mockReturnValue(new Promise<void>((resolve) => (endOther = resolve)));
    const console = { ...started().launch, process_name: other.name } as RobotLaunch; // e.g. the robot console's run
    await expect(robotJs.startWithRobotJs(console)).resolves.toMatchObject({ outcome: "started" });
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(tab.getStopUnsureRun()).toBe(7);
    const seen: (number | null)[] = [];
    tab.subscribeRobotSession(() => seen.push(tab.getStopUnsureRun()));
    endOther();
    await vi.advanceTimersByTimeAsync(0);
    expect(seen).toEqual([7]); // told, and the message is still run 7's
    tab.endJob();
    await vi.advanceTimersByTimeAsync(0);
    expect(seen).toEqual([7, null]);
  });

  it("says nothing when the job ends by itself between two attempts", async () => {
    const tab = await launched();
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    tab.endJob();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(tab.getStopUnsureRun()).toBeNull();
  });

  it("has no process to stop for a mock run: only the heartbeats stop", async () => {
    const tab = await launched("mock");
    robot.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(tab.getRobotSession()).toBeNull();
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });
});

describe("a cancel accepted after another run took the tab's session", () => {
  it("stops the job of a run that was still starting when its cancel was sent: the start answered and run 8 took the session before the answer", async () => {
    vi.resetModules();
    const tab = { ...(await import("./robot-launch")), ...(await import("./robot-session")) };
    let found: (list: (typeof PROCESS)[]) => void = () => undefined;
    sdk.getProcesses.mockReturnValueOnce(new Promise((resolve) => (found = resolve)));
    sdk.startJob.mockReturnValue(new Promise(() => undefined));
    const starting = tab.launchStartedRun(started()); // run 7: Robot JS has not answered yet
    let accept: () => void = () => undefined;
    robot.cancelRobotRun.mockReturnValueOnce(new Promise<void>((resolve) => (accept = resolve)));
    const fromCard = tab.cancelRunFromCard(7); // sent while run 7 has no session
    found([PROCESS]);
    await expect(starting).resolves.toBeNull(); // not cancelled yet for this tab: run 7 gets its session
    expect(tab.getRobotSession()?.runId).toBe(7);
    tab.startRobotSession(8, started("mock").launch as RobotLaunch); // another run takes the session
    accept();
    await fromCard;
    await vi.advanceTimersByTimeAsync(0);
    expect(sdk.stopProcess.mock.calls).toEqual([[PROCESS]]); // run 7's job, once
    expect(tab.getRobotSession()?.runId).toBe(8);
    tab.stopRobotSession();
  });

  it("stops the job of a run whose session was taken before its cancel was sent, and says so when the robot refuses", async () => {
    const tab = await launched();
    tab.startRobotSession(8, started("mock").launch as RobotLaunch);
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    await tab.cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(tab.CANCELLED_STOP_ATTEMPTS);
    expect(tab.getStopUnsureRun()).toBe(7);
    expect(tab.getRobotSession()?.runId).toBe(8);
    expect(robot.sendHeartbeat).not.toHaveBeenCalledWith(7);
    tab.stopRobotSession();
  });

  it("asks nothing once that run's job has ended, also when a later job of the process runs", async () => {
    const tab = await launched();
    tab.startRobotSession(8, started("mock").launch as RobotLaunch);
    tab.endJob();
    await vi.advanceTimersByTimeAsync(0);
    sdk.startJob.mockReturnValue(new Promise(() => undefined));
    const robotJs = await import("./robot-js");
    await expect(robotJs.startWithRobotJs(started().launch as RobotLaunch)).resolves.toMatchObject({ outcome: "started" });
    await tab.cancelRunFromCard(7);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    tab.stopRobotSession();
  });
});

describe("the heartbeat says the run is over for another reason", () => {
  // lib/robot.ts answers "stopped" for run_completed, run_failed, run_expired, a 409 with no code and a 404.
  it("stops the heartbeats and leaves the process alone", async () => {
    const tab = await launched();
    robot.sendHeartbeat.mockResolvedValue("stopped");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(tab.getRobotSession()).toBeNull();
    await vi.advanceTimersByTimeAsync(4 * BEAT_MS);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(1);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });

  it("keeps beating, and stops nothing, through an error", async () => {
    const tab = await launched();
    robot.sendHeartbeat.mockResolvedValue("error");
    await vi.advanceTimersByTimeAsync(2 * BEAT_MS);
    expect(tab.getRobotSession()?.runId).toBe(7);
    expect(robot.sendHeartbeat).toHaveBeenCalledTimes(2);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });
});
