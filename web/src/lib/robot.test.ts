import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));

vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return { ...actual, API_BASE: "https://api.test/api/v1", apiFetch: api.apiFetch };
});
vi.mock("./oidc", () => ({ getAccessToken: vi.fn(), getUserManager: vi.fn(), renewSilently: vi.fn() }));

import { ApiError } from "./api";
import { abandonRun, isActiveRun, openRobotTask, robotStepLabel, sendHeartbeat, startRobotRun } from "./robot";
import type { TaskOut } from "@/types";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

function task(overrides: Partial<TaskOut>): TaskOut {
  return { id: 1, seq: 1, step_type: "human", state: "assigned", can_run_robot: false, ...overrides } as TaskOut;
}

describe("openRobotTask", () => {
  it("returns the first open robot step with an id", () => {
    const robot = task({ id: 3, step_type: "robot", state: "assigned" });
    const timeline = [task({ id: 2, step_type: "robot", state: "done" }), task({ id: null, step_type: "robot", state: "upcoming" }), robot];
    expect(openRobotTask({ timeline })).toBe(robot);
  });

  it("returns null when no robot step is open", () => {
    expect(openRobotTask({ timeline: [task({}), task({ step_type: "robot", state: "submitted" })] })).toBeNull();
  });
});

describe("isActiveRun", () => {
  it.each([
    ["queued", true],
    ["ready", true],
    ["running", true],
    ["done", false],
    ["failed", false],
    ["expired", false],
    ["cancelled", false],
  ] as const)("%s -> %s", (status, expected) => {
    expect(isActiveRun(status)).toBe(expected);
  });
});

describe("robot API calls", () => {
  it("starts a run with POST /tasks/{id}/robot-run", async () => {
    api.apiFetch.mockResolvedValue({ data: { run_id: 9, status: "queued" }, total: null });
    await expect(startRobotRun(5)).resolves.toEqual({ run_id: 9, status: "queued" });
    expect(api.apiFetch).toHaveBeenCalledWith("/tasks/5/robot-run", { method: "POST" });
  });

  it.each([
    [409, "stopped"],
    [404, "stopped"],
    [500, "error"],
    [0, "error"],
  ])("heartbeat answered %s -> %s", async (status, expected) => {
    api.apiFetch.mockRejectedValue(new ApiError(status, "x"));
    await expect(sendHeartbeat(7)).resolves.toBe(expected);
  });

  it.each([
    ["run_cancelled", "cancelled"],
    ["run_completed", "stopped"],
    ["run_failed", "stopped"],
    ["run_expired", "stopped"],
    [null, "stopped"],
    ["something_new", "stopped"],
  ])("heartbeat answered 409 with code %s -> %s", async (code, expected) => {
    api.apiFetch.mockRejectedValue(new ApiError(409, "x", null, code));
    await expect(sendHeartbeat(7)).resolves.toBe(expected);
  });

  it("reads run_cancelled from a 409 only: a 404 or a 500 that carried it changes nothing", async () => {
    api.apiFetch.mockRejectedValue(new ApiError(404, "x", null, "run_cancelled"));
    await expect(sendHeartbeat(7)).resolves.toBe("stopped");
    api.apiFetch.mockRejectedValue(new ApiError(500, "x", null, "run_cancelled"));
    await expect(sendHeartbeat(7)).resolves.toBe("error");
  });

  it("heartbeat 204 -> ok", async () => {
    api.apiFetch.mockResolvedValue({ data: null, total: null });
    await expect(sendHeartbeat(7)).resolves.toBe("ok");
    expect(api.apiFetch).toHaveBeenCalledWith("/robot-runs/7/heartbeat", { method: "POST" });
  });
});

describe("abandonRun", () => {
  it("beacons the launch token as text/plain JSON", async () => {
    const sendBeacon = vi.fn(() => true);
    vi.stubGlobal("navigator", { sendBeacon });

    expect(abandonRun(7, "launch-token")).toBe(true);
    const [url, body] = sendBeacon.mock.calls[0] as unknown as [string, Blob];
    expect(url).toBe("https://api.test/api/v1/robot-runs/7/abandon");
    expect(body.type).toBe("text/plain");
    expect(JSON.parse(await body.text())).toEqual({ token: "launch-token" });
  });

  it("returns false without sendBeacon", () => {
    vi.stubGlobal("navigator", {});
    expect(abandonRun(7, "t")).toBe(false);
  });
});

describe("robotStepLabel", () => {
  it("shows the Arabic step name", () => {
    expect(robotStepLabel({ name: "open_portal", name_ar: "فتح البوابة" })).toBe("فتح البوابة");
  });

  it("falls back to the contract name when name_ar is missing or blank", () => {
    expect(robotStepLabel({ name: "open_portal" })).toBe("open_portal");
    expect(robotStepLabel({ name: "open_portal", name_ar: null })).toBe("open_portal");
    expect(robotStepLabel({ name: "open_portal", name_ar: "  " })).toBe("open_portal");
  });
});
