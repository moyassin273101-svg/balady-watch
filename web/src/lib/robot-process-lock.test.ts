import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeLocks, type FakeLocks } from "./robot-locks.fixture";
import type { RobotLaunch } from "@/types";

/** One local robot behind every tab: each `startJob` runs until the test ends it. */
const sdk = vi.hoisted(() => ({
  settings: { disableTelemetry: false },
  on: vi.fn(),
  init: vi.fn(),
  getProcesses: vi.fn(),
  createJob: vi.fn((id: string) => ({ id })),
  startJob: vi.fn(),
  stopProcess: vi.fn((): Promise<void> => Promise.resolve()),
}));
vi.mock("@uipath/robot", () => ({ UiPathRobot: sdk }));

const launch: RobotLaunch = {
  provider: "uipath",
  mode: "attended",
  process_name: "Balady_License",
  launch_token: "launch-token",
  heartbeat_seconds: 15,
  input_arguments: { in_BW_Input: "{}" },
};
const other: RobotLaunch = { ...launch, process_name: "Masar_Clearance" };

let endJobs: (() => void)[] = [];
let locks: FakeLocks;

/** A tab: its own copy of the modules, the same browser (`navigator.locks`) and robot. */
async function openTab(): Promise<typeof import("./robot-js")> {
  vi.resetModules();
  return import("./robot-js");
}

beforeEach(() => {
  locks = fakeLocks();
  endJobs = [];
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", { locks });
  sdk.getProcesses.mockResolvedValue([
    { id: "p1", name: "Balady_License" },
    { id: "p2", name: "Masar_Clearance" },
  ]);
  sdk.startJob.mockImplementation(() => new Promise<void>((resolve) => endJobs.push(resolve)));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("one job of a process among the browser's tabs", () => {
  it("refuses a second tab's start of the same process while the first tab's job runs", async () => {
    const first = await openTab();
    const second = await openTab();
    await expect(first.launchWithRobotJs(launch)).resolves.toBe("started");
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("busy");
    expect(sdk.createJob).toHaveBeenCalledTimes(1);
    expect(sdk.startJob).toHaveBeenCalledTimes(1);
  });

  it("refuses the second of two starts sent from two tabs at the same moment", async () => {
    const first = await openTab();
    const second = await openTab();
    const outcomes = await Promise.all([first.launchWithRobotJs(launch), second.launchWithRobotJs(launch)]);
    expect(outcomes.sort()).toEqual(["busy", "started"]);
    expect(sdk.startJob).toHaveBeenCalledTimes(1);
  });

  it("lets the second tab start the process once the first tab's job has ended", async () => {
    const first = await openTab();
    const second = await openTab();
    const started = await first.startWithRobotJs(launch);
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("busy");
    endJobs[0]();
    await (started.outcome === "started" && started.finished);
    await vi.waitFor(() => expect(locks.held.size).toBe(0));
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("started");
  });

  it("keeps the lock until the job ends, not until the start answered", async () => {
    const tab = await openTab();
    await tab.launchWithRobotJs(launch);
    expect([...locks.held]).toEqual(["balady-watch:robot-process:Balady_License"]);
  });

  it("frees the process once the robot took a stop, also when the job's end is never reported", async () => {
    const first = await openTab();
    const second = await openTab();
    await first.launchWithRobotJs(launch);
    await expect(first.stopCurrentProcess("Balady_License")).resolves.toBe(true);
    expect(locks.held.size).toBe(0);
    // As in one tab before the lock: a stop the robot took no longer keeps the process busy.
    await expect(first.launchWithRobotJs(launch)).resolves.toBe("started");
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("busy");
  });

  it("keeps the process when the robot refused the stop", async () => {
    sdk.stopProcess.mockRejectedValueOnce(new Error("refused"));
    const first = await openTab();
    const second = await openTab();
    await first.launchWithRobotJs(launch);
    await expect(first.stopCurrentProcess("Balady_License")).resolves.toBe(false);
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("busy");
  });

  it("does not hold another process back", async () => {
    const first = await openTab();
    const second = await openTab();
    await first.launchWithRobotJs(launch);
    await expect(second.launchWithRobotJs(other)).resolves.toBe("started");
  });

  it("frees the process when nothing was started", async () => {
    sdk.getProcesses.mockResolvedValueOnce([]);
    const first = await openTab();
    const second = await openTab();
    await expect(first.launchWithRobotJs(launch)).resolves.toBe("processMissing");
    expect(locks.held.size).toBe(0);
    await expect(second.launchWithRobotJs(launch)).resolves.toBe("started");
  });

  it("frees the process when the start throws", async () => {
    sdk.createJob.mockImplementationOnce(() => {
      throw new Error("no job");
    });
    const tab = await openTab();
    await expect(tab.launchWithRobotJs(launch)).resolves.toBe("failed");
    expect(locks.held.size).toBe(0);
  });
});

describe("without Web Locks", () => {
  it("starts as before when the browser has no Web Locks (the per-tab rule still holds)", async () => {
    vi.stubGlobal("navigator", {});
    const tab = await openTab();
    await expect(tab.launchWithRobotJs(launch)).resolves.toBe("started");
    await expect(tab.launchWithRobotJs(launch)).resolves.toBe("busy");
  });

  it("starts as before when Web Locks refuses the request", async () => {
    vi.stubGlobal("navigator", { locks: { request: () => Promise.reject(new Error("SecurityError")) } });
    const tab = await openTab();
    await expect(tab.launchWithRobotJs(launch)).resolves.toBe("started");
  });

  it("starts as before when Web Locks throws", async () => {
    const request = (): never => {
      throw new Error("SecurityError");
    };
    vi.stubGlobal("navigator", { locks: { request } });
    const tab = await openTab();
    await expect(tab.launchWithRobotJs(launch)).resolves.toBe("started");
  });
});

describe("the run's lock", () => {
  it("is one per run among the tabs, and says whether a tab holds it (null: cannot be known)", async () => {
    const { acquireRunLock, isRunLockHeld } = await import("./robot-process-lock");
    await expect(isRunLockHeld(7)).resolves.toBe(false);
    const lock = await acquireRunLock(7);
    await expect(acquireRunLock(7)).resolves.toBeNull();
    await expect(isRunLockHeld(7)).resolves.toBe(true);
    // Another run, also of the same process, and a run whose number only starts the same.
    await expect(isRunLockHeld(8)).resolves.toBe(false);
    await expect(isRunLockHeld(70)).resolves.toBe(false);
    lock?.release();
    await vi.waitFor(() => expect(locks.held.size).toBe(0));
    await expect(isRunLockHeld(7)).resolves.toBe(false);
    vi.stubGlobal("navigator", { locks: { query: () => Promise.reject(new Error("no")) } });
    await expect(isRunLockHeld(7)).resolves.toBeNull();
    vi.stubGlobal("navigator", {});
    await expect(isRunLockHeld(7)).resolves.toBeNull();
    await expect(acquireRunLock(7)).resolves.not.toBeNull();
  });
});
