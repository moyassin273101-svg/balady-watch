import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RobotLaunch, RobotRunStarted } from "@/types";

/**
 * The case page is open on the run this tab launched. Its run list (refreshed every 5 s and
 * on stream events) hands each new list to `endSessionOfFinishedRun`: this is the whole
 * decision of the panel's `useStopFinishedSession`, driven here with the real session and
 * the real lib/robot-js.ts over a fake UiPathRobot. (No component is rendered: the web has
 * no DOM test library.)
 */
const api = vi.hoisted(() => ({ sendHeartbeat: vi.fn(), abandonRun: vi.fn(), cancelRobotRun: vi.fn() }));
vi.mock("./oidc", () => ({ getAccessToken: vi.fn(), getUserManager: vi.fn(), renewSilently: vi.fn() }));
vi.mock("./robot", async (original) => ({ ...(await original<typeof import("./robot")>()), ...api }));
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
const order: string[] = [];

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

/** Fresh modules, run 7 launched from this tab, and the session's end recorded in `order`. */
async function caseOpen(provider: RobotLaunch["provider"] = "uipath") {
  vi.resetModules();
  const launchLib = await import("./robot-launch");
  const session = await import("./robot-session");
  sdk.startJob.mockReturnValue(new Promise(() => undefined));
  await expect(launchLib.launchStartedRun(started(provider))).resolves.toBeNull();
  session.subscribeRobotSession(() => order.push(session.getRobotSession() === null ? "session ended" : "session"));
  return { ...launchLib, ...session };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
  vi.stubGlobal("window", { addEventListener: vi.fn(), removeEventListener: vi.fn() });
  // No Web Locks here: the per-tab rule alone (the tabs' lock: robot-process-lock.test.ts).
  vi.stubGlobal("navigator", {});
  order.length = 0;
  sdk.getProcesses.mockResolvedValue([PROCESS]);
  sdk.stopProcess.mockImplementation(async () => void order.push("stop asked"));
  api.sendHeartbeat.mockResolvedValue("ok");
  api.cancelRobotRun.mockResolvedValue(undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("the case page is open and the run is cancelled from another browser", () => {
  it("stops the robot process once, and the session ends", async () => {
    const tab = await caseOpen();
    tab.endSessionOfFinishedRun([{ id: 7, status: "running" }]); // a refresh while it runs
    expect(tab.getRobotSession()?.runId).toBe(7);
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]); // the list shows the cancel, before any heartbeat
    await vi.advanceTimersByTimeAsync(0);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(sdk.stopProcess).toHaveBeenCalledWith(PROCESS);
    expect(tab.getRobotSession()).toBeNull();
    // The session ends only after the robot took the stop.
    expect(order).toEqual(["stop asked", "session ended"]);
    await vi.advanceTimersByTimeAsync(4 * BEAT_MS);
    expect(api.sendHeartbeat).not.toHaveBeenCalled(); // the heartbeats ended with the session
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("is one stop when the list and a heartbeat both learn it: the list first", async () => {
    const tab = await caseOpen();
    let answer: (outcome: string) => void = () => undefined;
    api.sendHeartbeat.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    await vi.advanceTimersByTimeAsync(BEAT_MS); // a heartbeat is on its way
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]);
    answer("cancelled");
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
    expect(tab.getStopUnsureRun()).toBeNull();
  });

  it("is one stop when the heartbeat learns it first and the list shows it after", async () => {
    const tab = await caseOpen();
    api.sendHeartbeat.mockResolvedValue("cancelled");
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]);
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]); // and every later refresh
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("is one stop when the card's own cancel in this tab and the list both see it", async () => {
    const tab = await caseOpen();
    await expect(tab.cancelRunFromCard(7)).resolves.toBeUndefined();
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("asks again when the robot refuses, keeps the session meanwhile, then says so on the card", async () => {
    const tab = await caseOpen();
    sdk.stopProcess.mockRejectedValue(new Error("refused"));
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]);
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]); // a refresh while the stop is asked again
    expect(tab.getRobotSession()?.runId).toBe(7);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(tab.CANCELLED_STOP_ATTEMPTS);
    expect(tab.getStopUnsureRun()).toBe(7);
    expect(tab.getRobotSession()).toBeNull();
  });
});

describe("the case page is open and the run ends another way", () => {
  it.each(["done", "failed", "expired"] as const)("a %s run: the session ends and nothing is stopped", async (status) => {
    const tab = await caseOpen();
    tab.endSessionOfFinishedRun([{ id: 7, status }]);
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(tab.getRobotSession()).toBeNull();
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    expect(api.sendHeartbeat).not.toHaveBeenCalled();
  });

  it.each(["queued", "ready", "running"] as const)("a %s run keeps its session and its heartbeats", async (status) => {
    const tab = await caseOpen();
    tab.endSessionOfFinishedRun([{ id: 7, status }]);
    await vi.advanceTimersByTimeAsync(BEAT_MS);
    expect(tab.getRobotSession()?.runId).toBe(7);
    expect(api.sendHeartbeat).toHaveBeenCalledTimes(1);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    tab.stopRobotSession();
  });

  it("another run of the case cancelled, or a list without the tab's run: nothing changes", async () => {
    const tab = await caseOpen();
    tab.endSessionOfFinishedRun([{ id: 6, status: "cancelled" }]);
    tab.endSessionOfFinishedRun([]);
    await vi.advanceTimersByTimeAsync(0);
    expect(tab.getRobotSession()?.runId).toBe(7);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    tab.stopRobotSession();
  });

  it("a cancelled mock run has no process: the session just ends", async () => {
    const tab = await caseOpen("mock");
    tab.endSessionOfFinishedRun([{ id: 7, status: "cancelled" }]);
    await vi.advanceTimersByTimeAsync(0);
    expect(tab.getRobotSession()).toBeNull();
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });
});
