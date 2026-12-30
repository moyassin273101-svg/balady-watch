import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RobotLaunch } from "@/types";

/** A fake UiPathRobot that records the order of everything done to it. */
const sdk = vi.hoisted(() => {
  const log: string[] = [];
  const handlers = new Map<string, () => void>();
  const settings = {
    _disable: false,
    get disableTelemetry(): boolean {
      return this._disable;
    },
    set disableTelemetry(value: boolean) {
      log.push(`disableTelemetry=${value}`);
      this._disable = value;
    },
  };
  return {
    log,
    handlers,
    settings,
    on: vi.fn((event: string, handler: () => void) => {
      log.push(`on:${event}`);
      handlers.set(event, handler);
    }),
    init: vi.fn(() => log.push("init")),
    getProcesses: vi.fn(),
    createJob: vi.fn((id: string) => ({ id })),
    startJob: vi.fn((): Promise<unknown> => Promise.resolve({})),
    stopProcess: vi.fn((): Promise<void> => Promise.resolve()),
  };
});

vi.mock("@uipath/robot", () => ({ UiPathRobot: sdk }));

const TOKEN = "cb-token-SECRET";
const launch: RobotLaunch = {
  provider: "uipath",
  mode: "attended",
  process_name: "Balady_License",
  launch_token: "launch-SECRET",
  heartbeat_seconds: 15,
  input_arguments: { in_BW_Input: JSON.stringify({ callback_token: TOKEN }) },
};

async function freshModule(): Promise<typeof import("./robot-js")> {
  vi.resetModules();
  return import("./robot-js");
}

beforeEach(() => {
  vi.stubGlobal("window", {});
  // No Web Locks here: the per-tab rule alone (the tabs' lock: robot-process-lock.test.ts).
  vi.stubGlobal("navigator", {});
  sdk.log.length = 0;
  sdk.handlers.clear();
  sdk.settings._disable = false;
  sdk.getProcesses.mockResolvedValue([{ id: "p1", name: "Balady_License" }]);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("Robot JS telemetry (mandatory)", () => {
  it("disables telemetry when the SDK loads", async () => {
    const { loadRobotJs } = await freshModule();
    await loadRobotJs();
    expect(sdk.settings.disableTelemetry).toBe(true);
  });

  it("disables telemetry before init() or any other SDK call", async () => {
    const { launchWithRobotJs } = await freshModule();
    await launchWithRobotJs(launch);
    expect(sdk.log[0]).toBe("disableTelemetry=true");
    expect(sdk.log.indexOf("disableTelemetry=true")).toBeLessThan(sdk.log.indexOf("init"));
  });
});

describe("launchWithRobotJs", () => {
  it("starts the named process with the launch input arguments", async () => {
    const { launchWithRobotJs } = await freshModule();
    await expect(launchWithRobotJs(launch)).resolves.toBe("started");
    expect(sdk.createJob).toHaveBeenCalledWith("p1", launch.input_arguments);
    expect(sdk.startJob).toHaveBeenCalledWith({ id: "p1" });
  });

  it("reports a process missing from this PC", async () => {
    sdk.getProcesses.mockResolvedValue([{ id: "p2", name: "Other" }]);
    const { launchWithRobotJs } = await freshModule();
    await expect(launchWithRobotJs(launch)).resolves.toBe("processMissing");
    expect(sdk.createJob).not.toHaveBeenCalled();
  });

  it("returns missing when the SDK reports missing-components", async () => {
    sdk.getProcesses.mockImplementation(() => {
      sdk.handlers.get("missing-components")?.();
      return new Promise(() => undefined);
    });
    const { launchWithRobotJs } = await freshModule();
    await expect(launchWithRobotJs(launch)).resolves.toBe("missing");
  });

  it("returns missing in a non-browser context without loading the SDK", async () => {
    vi.stubGlobal("window", undefined);
    const { launchWithRobotJs } = await freshModule();
    await expect(launchWithRobotJs(launch)).resolves.toBe("missing");
    expect(sdk.init).not.toHaveBeenCalled();
  });

  it("never logs or returns the input arguments or tokens on failure", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((m) => vi.spyOn(console, m));
    sdk.getProcesses.mockRejectedValue(new Error(`boom ${launch.input_arguments.in_BW_Input}`));
    const { launchWithRobotJs } = await freshModule();

    const outcome = await launchWithRobotJs(launch);
    expect(outcome).toBe("failed");
    expect(JSON.stringify(outcome)).not.toContain("SECRET");
    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
  });
});

describe("startWithRobotJs", () => {
  it("says how the job ended, without its output or its error", async () => {
    const { startWithRobotJs } = await freshModule();
    sdk.startJob.mockResolvedValueOnce({ out_Token: TOKEN });
    const good = await startWithRobotJs(launch);
    expect(good.outcome).toBe("started");
    await expect(good.outcome === "started" && good.finished).resolves.toBe(true);

    sdk.startJob.mockRejectedValueOnce(new Error(`faulted ${TOKEN}`));
    const bad = await startWithRobotJs(launch);
    await expect(bad.outcome === "started" && bad.finished).resolves.toBe(false);
  });

  it("starts nothing when the process is not on this PC", async () => {
    sdk.getProcesses.mockResolvedValue([]);
    const { startWithRobotJs } = await freshModule();
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "processMissing" });
    expect(sdk.startJob).not.toHaveBeenCalled();
  });
});

const PROCESS = { id: "p1", name: "Balady_License" };
/** A job that runs until the test ends it. */
function runningJob(): { end: (error?: Error) => void } {
  let end: (error?: Error) => void = () => undefined;
  const job = new Promise((resolve, reject) => (end = (error) => (error ? reject(error) : resolve({}))));
  sdk.startJob.mockReturnValueOnce(job);
  return { end: (error) => end(error) };
}

describe("stopCurrentProcess", () => {
  it("stops the process this tab started, by the process it started with", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    runningJob();
    await startWithRobotJs(launch);
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess.mock.calls).toEqual([[PROCESS]]);
  });

  it("sends one stop: a second call, also a later one, gets the first one's answer", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(false);
    runningJob();
    await startWithRobotJs(launch);
    await expect(Promise.all([stopCurrentProcess(PROCESS.name), stopCurrentProcess(PROCESS.name)])).resolves.toEqual([
      true,
      true,
    ]);
    // The robot took it and the job has not ended yet: still true, and nothing is sent again.
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("sends nothing once the job ended", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    const job = runningJob();
    const started = await startWithRobotJs(launch);
    job.end();
    await (started.outcome === "started" && started.finished);
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(false);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
  });

});

describe("stopCurrentProcess with more than one job", () => {
  it("refuses a second start while the first job runs, and the first stays stoppable", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    runningJob();
    await startWithRobotJs(launch);
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "busy" });
    expect(sdk.startJob).toHaveBeenCalledTimes(1);
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess.mock.calls).toEqual([[PROCESS]]);
  });

  it("accepts the next start once the robot took the stop, though the old job's promise is still open", async () => {
    const { startWithRobotJs, stopCurrentProcess, runningJobOf } = await freshModule();
    const old = runningJob();
    const one = await startWithRobotJs(launch);
    await stopCurrentProcess(PROCESS.name);
    const next = runningJob();
    const two = await startWithRobotJs(launch);
    expect(two.outcome).toBe("started");
    old.end(new Error("stopped")); // the old job ends late: the new job's record stays
    await (one.outcome === "started" && one.finished);
    expect(runningJobOf(PROCESS.name)).not.toBeNull();
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(2);
    next.end();
    await (two.outcome === "started" && two.finished);
    expect(runningJobOf(PROCESS.name)).toBeNull();
  });

  it("leaves the next job stoppable when an older job's stop answers late", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    let answer: () => void = () => undefined;
    sdk.stopProcess.mockReturnValueOnce(new Promise<void>((resolve) => (answer = resolve)));
    const first = runningJob();
    const started = await startWithRobotJs(launch);
    const stopping = stopCurrentProcess(PROCESS.name);
    await Promise.resolve();
    first.end(); // the first job ends on its own while its stop waits
    await (started.outcome === "started" && started.finished);
    answer(); // late: its job is gone, and no other job was started meanwhile (see "busy" below)
    await expect(stopping).resolves.toBe(true);
    runningJob();
    await startWithRobotJs(launch); // the same process, for the next run
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(2);
  });

});

describe("stopCurrentProcess: another process, a failure, the job's end", () => {
  it("sends nothing for another process than the one started here", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    runningJob();
    await startWithRobotJs(launch);
    await expect(stopCurrentProcess("Other_Process")).resolves.toBe(false);
    expect(sdk.stopProcess).not.toHaveBeenCalled();
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
  });

  it("keeps the process for another try when the stop fails, and logs nothing", async () => {
    const spies = [vi.spyOn(console, "log"), vi.spyOn(console, "warn"), vi.spyOn(console, "error")];
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    runningJob();
    const started = await startWithRobotJs(launch);
    sdk.stopProcess.mockRejectedValueOnce(new Error(`refused ${TOKEN}`));
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(false);
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(2);
    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
    expect(started.outcome).toBe("started");
  });

  it("keeps saying how the job ended after a stop", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    const job = runningJob();
    const started = await startWithRobotJs(launch);
    await stopCurrentProcess(PROCESS.name);
    job.end(new Error(`stopped ${TOKEN}`));
    await expect(started.outcome === "started" && started.finished).resolves.toBe(false);
  });
});

/** A promise the test settles. */
function deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((done) => (resolve = done));
  return { promise, resolve };
}

describe("one start or stop of a process at a time", () => {
  it("refuses a second start of the process while the first start has not answered", async () => {
    const { startWithRobotJs, stopCurrentProcess, runningJobOf } = await freshModule();
    const processes = deferred<(typeof PROCESS)[]>();
    sdk.getProcesses.mockReturnValueOnce(processes.promise); // Robot JS has not answered the first start
    runningJob();
    const first = startWithRobotJs(launch);
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "busy" });
    expect(sdk.startJob).not.toHaveBeenCalled();
    processes.resolve([PROCESS]);
    expect((await first).outcome).toBe("started");
    expect(sdk.startJob).toHaveBeenCalledTimes(1);
    // The stop meant for the first run (cancelled while it started) reaches one job only.
    expect(runningJobOf(PROCESS.name)).not.toBeNull();
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true);
    expect(sdk.stopProcess).toHaveBeenCalledTimes(1);
  });

  it("accepts a start of another process meanwhile, and of the same one once the first answered", async () => {
    const OTHER = { id: "p2", name: "Civil_Defense" };
    const { startWithRobotJs } = await freshModule();
    const processes = deferred<(typeof PROCESS)[]>();
    sdk.getProcesses.mockReturnValueOnce(processes.promise).mockResolvedValue([PROCESS, OTHER]);
    const first = startWithRobotJs(launch);
    await expect(startWithRobotJs({ ...launch, process_name: OTHER.name })).resolves.toMatchObject({
      outcome: "started",
    });
    processes.resolve([]);
    await expect(first).resolves.toEqual({ outcome: "processMissing" }); // a failed start frees the name too
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
  });

  it("starts nothing when Robot JS answers a start that was already reported missing", async () => {
    const { startWithRobotJs, stopCurrentProcess, runningJobOf } = await freshModule();
    const late = deferred<(typeof PROCESS)[]>();
    sdk.getProcesses.mockReturnValueOnce(late.promise);
    const first = startWithRobotJs(launch);
    await vi.waitFor(() => expect(sdk.getProcesses).toHaveBeenCalledTimes(1));
    sdk.handlers.get("missing-components")?.();
    await expect(first).resolves.toEqual({ outcome: "missing" });
    // The name is free again: the next run's job starts and is the one on record.
    const job = runningJob();
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
    late.resolve([PROCESS]); // the first call's answer, at last
    await new Promise((done) => setTimeout(done, 0));
    expect(sdk.createJob).toHaveBeenCalledTimes(1);
    expect(sdk.startJob).toHaveBeenCalledTimes(1);
    expect(runningJobOf(PROCESS.name)).not.toBeNull();
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true); // still stoppable
    job.end();
    await new Promise((done) => setTimeout(done, 0));
    expect(runningJobOf(PROCESS.name)).toBeNull();
  });

  it("starts nothing when the missing-components event and the SDK's answer come together", async () => {
    const { startWithRobotJs, runningJobOf } = await freshModule();
    const late = deferred<(typeof PROCESS)[]>();
    sdk.getProcesses.mockReturnValueOnce(late.promise);
    const first = startWithRobotJs(launch);
    await vi.waitFor(() => expect(sdk.getProcesses).toHaveBeenCalledTimes(1));
    sdk.handlers.get("missing-components")?.();
    late.resolve([PROCESS]); // in the same task as the event
    await expect(first).resolves.toEqual({ outcome: "missing" });
    await new Promise((done) => setTimeout(done, 0));
    expect(sdk.startJob).not.toHaveBeenCalled();
    expect(runningJobOf(PROCESS.name)).toBeNull();
  });
});

describe("a start while a stop is in flight, and what counts as running", () => {
  it("refuses a start while a stop of the process has not been answered, then accepts it", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    const taken = deferred<void>();
    sdk.stopProcess.mockReturnValueOnce(taken.promise);
    runningJob();
    await startWithRobotJs(launch);
    const stopping = stopCurrentProcess(PROCESS.name);
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "busy" });
    taken.resolve();
    await expect(stopping).resolves.toBe(true);
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
    expect(sdk.startJob).toHaveBeenCalledTimes(2);
  });

  it("refuses a start while a stop is unanswered even after its job ended by itself", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    const taken = deferred<void>();
    sdk.stopProcess.mockReturnValueOnce(taken.promise);
    const job = runningJob();
    const started = await startWithRobotJs(launch);
    const stopping = stopCurrentProcess(PROCESS.name);
    job.end();
    await (started.outcome === "started" && started.finished);
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "busy" }); // the stop could reach it
    taken.resolve();
    await stopping;
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
  });

  it("stays busy after a stop the robot refused, until a stop is taken", async () => {
    const { startWithRobotJs, stopCurrentProcess } = await freshModule();
    runningJob();
    await startWithRobotJs(launch);
    sdk.stopProcess.mockRejectedValueOnce(new Error("refused"));
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(false);
    await expect(startWithRobotJs(launch)).resolves.toEqual({ outcome: "busy" }); // the job still runs
    await expect(stopCurrentProcess(PROCESS.name)).resolves.toBe(true); // sent again
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
  });

  it("says a process is running only until its job ends", async () => {
    const { startWithRobotJs, runningJobOf } = await freshModule();
    expect(runningJobOf(PROCESS.name)).toBeNull();
    const job = runningJob();
    const started = await startWithRobotJs(launch);
    expect(runningJobOf(PROCESS.name)).not.toBeNull();
    job.end();
    await (started.outcome === "started" && started.finished);
    expect(runningJobOf(PROCESS.name)).toBeNull();
  });
});

describe("several calls waiting when the SDK reports missing-components", () => {
  it("answers a check and a start that wait together, and leaves the process name free", async () => {
    const { checkRobotJs, startWithRobotJs } = await freshModule();
    sdk.getProcesses.mockReturnValue(new Promise(() => undefined)); // the robot never answers
    const check = checkRobotJs();
    const start = startWithRobotJs(launch);
    await vi.waitFor(() => expect(sdk.getProcesses).toHaveBeenCalledTimes(2));
    sdk.handlers.get("missing-components")?.();
    await expect(check).resolves.toEqual({ status: "missing", names: [] });
    await expect(start).resolves.toEqual({ outcome: "missing" });
    // The name is not left reserved: the next start is asked of the robot, not turned away as busy.
    sdk.getProcesses.mockResolvedValue([PROCESS]);
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
  });

  it("keeps the second call's wait when the first call settles before the event", async () => {
    const { checkRobotJs, startWithRobotJs } = await freshModule();
    sdk.getProcesses.mockResolvedValueOnce([PROCESS]).mockReturnValue(new Promise(() => undefined));
    const check = checkRobotJs();
    const start = startWithRobotJs(launch);
    await expect(check).resolves.toMatchObject({ status: "ok" }); // settled: only its own wait is removed
    sdk.handlers.get("missing-components")?.();
    await expect(start).resolves.toEqual({ outcome: "missing" });
    sdk.getProcesses.mockResolvedValue([PROCESS]);
    await expect(startWithRobotJs(launch)).resolves.toMatchObject({ outcome: "started" });
  });
});

describe("subscribeRobotJobs", () => {
  it("tells its subscribers when a job this tab started ends, until they unsubscribe", async () => {
    const { startWithRobotJs, subscribeRobotJobs, runningJobOf } = await freshModule();
    const ends: (() => void)[] = [];
    sdk.startJob.mockImplementation(() => new Promise<void>((resolve) => ends.push(resolve)));
    const heard = vi.fn(() => expect(runningJobOf(PROCESS.name)).toBeNull()); // told after the job is gone
    const unsubscribe = subscribeRobotJobs(heard);
    const first = await startWithRobotJs(launch);
    expect(heard).not.toHaveBeenCalled();
    ends[0]();
    if (first.outcome === "started") await first.finished;
    expect(heard).toHaveBeenCalledTimes(1);
    unsubscribe();
    const second = await startWithRobotJs(launch);
    ends[1]();
    if (second.outcome === "started") await second.finished;
    expect(heard).toHaveBeenCalledTimes(1);
  });
});

describe("checkRobotJs", () => {
  it("lists the local process names", async () => {
    const { checkRobotJs } = await freshModule();
    await expect(checkRobotJs()).resolves.toEqual({ status: "ok", names: ["Balady_License"] });
  });

  it("reports failed when getProcesses rejects (e.g. consent refused)", async () => {
    sdk.getProcesses.mockRejectedValue(new Error("consent_rejected"));
    const { checkRobotJs } = await freshModule();
    await expect(checkRobotJs()).resolves.toEqual({ status: "failed", names: [] });
  });
});
