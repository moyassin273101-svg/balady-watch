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
import type { RobotLaunch } from "@/types";

const KEY = "balady-watch:robot-launched-job:";
const LOCK = "balady-watch:robot-run:7";
const launch: RobotLaunch = {
  provider: "uipath",
  mode: "attended",
  process_name: "Balady_License",
  launch_token: "launch-SECRET",
  heartbeat_seconds: 15,
  input_arguments: { in_BW_Input: JSON.stringify({ callback_token: "cb-SECRET" }) },
};

let locks: FakeLocks;
let storage: ReturnType<typeof fakeStorage>;

/** The page loads (again): fresh modules, the same browser storage and locks. */
async function loadPage(): Promise<typeof import("./robot-previous-session") & typeof import("./robot-session")> {
  vi.resetModules();
  return { ...(await import("./robot-previous-session")), ...(await import("./robot-session")) };
}

/** What `subscribeRobotJobs` was given by the page loaded last: a job of the tab ended. */
function jobEnded(): void {
  robotJs.subscribeRobotJobs.mock.calls.at(-1)?.[0]();
}

beforeEach(() => {
  locks = fakeLocks();
  storage = fakeStorage();
  vi.stubGlobal("window", { addEventListener: vi.fn(), removeEventListener: vi.fn(), localStorage: storage });
  vi.stubGlobal("navigator", { locks });
  robotJs.runningJobOf.mockReturnValue({ job: 1 });
  robot.sendHeartbeat.mockResolvedValue("ok");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("a robot left by a closed or reloaded tab", () => {
  it("shows the notice after a reload while the run's job had not ended, and stops nothing", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    before.stopRobotSession(); // the timer of the page that goes away

    const after = await loadPage();
    const seen = vi.fn();
    after.subscribePreviousSession(seen);
    expect(after.getPreviousSessionRuns()).toEqual([]);
    await after.checkPreviousSession();
    expect(after.getPreviousSessionRuns()).toEqual([7]);
    expect(seen).toHaveBeenCalledTimes(1);
    // The operator decides: no stop, no cancel, no heartbeat for a run this page does not follow.
    expect(robotJs.stopCurrentProcess).not.toHaveBeenCalled();
    expect(robot.cancelRobotRun).not.toHaveBeenCalled();
    expect(robot.sendHeartbeat).not.toHaveBeenCalled();
    expect(after.getRobotSession()).toBeNull();
  });

  it("keeps no token in the browser's record", async () => {
    const page = await loadPage();
    page.startRobotSession(7, launch);
    expect([...storage.values.keys()]).toEqual([KEY + "7"]);
    const stored = storage.values.get(KEY + "7") ?? "";
    expect(JSON.parse(stored)).toEqual({ processName: "Balady_License", at: expect.any(Number) });
    expect(stored).not.toContain("SECRET");
    page.stopRobotSession();
  });

  it("shows nothing in the tab that follows the job itself", async () => {
    const page = await loadPage();
    page.startRobotSession(7, launch);
    await page.checkPreviousSession();
    expect(page.getPreviousSessionRuns()).toEqual([]);
    page.stopRobotSession();
  });

  it("shows nothing while another tab of the browser still follows the run's job", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    before.stopRobotSession();
    locks.held.add(LOCK); // the other tab holds the run's lock
    const second = await loadPage();
    await second.checkPreviousSession();
    expect(second.getPreviousSessionRuns()).toEqual([]);
  });

  it("shows nothing when the job ended before the page went away", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    robotJs.runningJobOf.mockReturnValue(null);
    jobEnded();
    expect(storage.values.size).toBe(0);
    before.stopRobotSession();
    const after = await loadPage();
    await after.checkPreviousSession();
    expect(after.getPreviousSessionRuns()).toEqual([]);
  });

  it("writes no record for a run without a job of this tab (another provider)", async () => {
    const page = await loadPage();
    page.startRobotSession(7, { ...launch, provider: "mock" });
    expect(storage.values.size).toBe(0);
    page.stopRobotSession();
  });

  it("shows the notice when Web Locks cannot say whether a tab follows the job", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    before.stopRobotSession();
    vi.stubGlobal("navigator", {});
    const after = await loadPage();
    await after.checkPreviousSession();
    expect(after.getPreviousSessionRuns()).toEqual([7]);
  });

  it("takes the notice and the record away once the operator has checked", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    before.stopRobotSession();
    const after = await loadPage();
    await after.checkPreviousSession();
    after.dismissPreviousSession();
    expect(after.getPreviousSessionRuns()).toEqual([]);
    expect(storage.values.size).toBe(0);
    const later = await loadPage();
    await later.checkPreviousSession();
    expect(later.getPreviousSessionRuns()).toEqual([]);
  });

  it("takes the notice away when the run is launched again from this page", async () => {
    const before = await loadPage();
    before.startRobotSession(7, launch);
    before.stopRobotSession();
    const after = await loadPage();
    await after.checkPreviousSession();
    after.startRobotSession(7, launch);
    expect(after.getPreviousSessionRuns()).toEqual([]);
    after.stopRobotSession();
  });
});

describe("the browser's record", () => {
  const record = (at: number, processName = "Balady_License"): string => JSON.stringify({ processName, at });

  it("drops a record no tab follows once it is too old, and anything that is not a record", async () => {
    const page = await loadPage();
    const now = Date.now();
    storage.values.set(KEY + "3", record(now - page.MAX_AGE_MS));
    storage.values.set(KEY + "4", record(now - page.MAX_AGE_MS + 1000));
    storage.values.set(KEY + "5", JSON.stringify({ processName: 5, at: now }));
    storage.values.set(KEY + "6", "not json");
    storage.values.set(KEY + "x", record(now));
    storage.values.set(KEY + "1e3", record(now)); // not the key of run 1000
    storage.values.set(KEY, record(now)); // not the key of run 0
    storage.values.set("someone-else", "kept");
    await page.checkPreviousSession(now);
    expect(page.getPreviousSessionRuns()).toEqual([4]);
    expect([...storage.values.keys()].sort()).toEqual([KEY + "4", "someone-else"]);
  });

  it("keeps the record of a job a tab still follows, however old and however many there are", async () => {
    const page = await loadPage();
    const now = Date.now();
    for (let runId = 1; runId <= 40; runId += 1) {
      storage.values.set(KEY + String(runId), record(now - 10 * page.MAX_AGE_MS));
      locks.held.add(`balady-watch:robot-run:${runId}`);
    }
    await page.checkPreviousSession(now);
    expect(page.getPreviousSessionRuns()).toEqual([]);
    expect(storage.values.size).toBe(40);
  });

  it("lets two tabs write and remove their records without losing the other's", async () => {
    const first = await loadPage();
    first.rememberLaunchedJob(7, "Balady_License");
    const second = await loadPage();
    second.rememberLaunchedJob(8, "Masar_Clearance");
    first.forgetLaunchedJob(7);
    expect([...storage.values.keys()]).toEqual([KEY + "8"]);
    first.rememberLaunchedJob(9, "Balady_License");
    second.forgetLaunchedJob(8);
    expect([...storage.values.keys()]).toEqual([KEY + "9"]);
  });

  it("does not show a record that went while the locks were asked about", async () => {
    const page = await loadPage();
    storage.values.set(KEY + "7", record(Date.now()));
    storage.values.set(KEY + "8", record(Date.now()));
    const query = locks.query;
    locks.query = () => {
      storage.values.delete(KEY + "7"); // its job ended in its own tab meanwhile
      return query();
    };
    await page.checkPreviousSession();
    expect(page.getPreviousSessionRuns()).toEqual([8]);
  });

  it("survives storage that is blocked", async () => {
    const page = await loadPage();
    const blocked = {
      get localStorage(): never {
        throw new Error("SecurityError");
      },
    };
    vi.stubGlobal("window", blocked);
    expect(() => page.rememberLaunchedJob(7, "Balady_License")).not.toThrow();
    expect(() => page.forgetLaunchedJob(7)).not.toThrow();
    await page.checkPreviousSession();
    expect(page.getPreviousSessionRuns()).toEqual([]);
  });

  it("never keeps a session from starting or ending when storage throws", async () => {
    const refuse = (): never => {
      throw new Error("QuotaExceededError");
    };
    const broken = { getItem: refuse, setItem: refuse, removeItem: refuse, key: refuse, length: 1 };
    vi.stubGlobal("window", { addEventListener: vi.fn(), removeEventListener: vi.fn(), localStorage: broken });
    vi.useFakeTimers();
    try {
      const page = await loadPage();
      expect(() => page.startRobotSession(7, launch)).not.toThrow();
      expect(page.getRobotSession()?.runId).toBe(7);
      await vi.advanceTimersByTimeAsync(15_000);
      expect(robot.sendHeartbeat).toHaveBeenCalledWith(7);
      robotJs.runningJobOf.mockReturnValue(null);
      expect(jobEnded).not.toThrow();
      expect(() => page.stopRobotSession()).not.toThrow();
    } finally {
      vi.useRealTimers();
    }
  });
});
