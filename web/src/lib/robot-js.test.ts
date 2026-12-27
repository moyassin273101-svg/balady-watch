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
    startJob: vi.fn(() => Promise.resolve({})),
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
