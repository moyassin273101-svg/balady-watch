import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => {
  class ApiError extends Error {
    constructor(
      readonly status: number,
      message: string,
    ) {
      super(message);
    }
  }
  return { ApiError, apiFetch: vi.fn(), SERVER_DOWN_MESSAGE: "down" };
});
vi.mock("./api", () => api);
const events = vi.hoisted(() => ({ openEventStream: vi.fn() }));
vi.mock("./event-stream", () => events);

import { getConsoleConfig, openConsoleStream, parseRunReady, reserveRun, sendConsoleHeartbeat } from "./robot-console-api";
import type { SseEvent } from "./sse";

beforeEach(() => void vi.clearAllMocks());

describe("parseRunReady", () => {
  it("reads the run id and the action", () => {
    expect(parseRunReady('{"run_id":7,"action":"renew"}')).toEqual({ runId: 7, action: "renew" });
  });

  it("refuses anything else", () => {
    for (const data of ["", "not json", "{}", '{"run_id":"7","action":"renew"}', '{"run_id":0,"action":"renew"}', '{"run_id":7}']) {
      expect(parseRunReady(data), data).toBeNull();
    }
  });

  it("drops fields the contract does not name (a process name in an event is never used)", () => {
    expect(parseRunReady('{"run_id":7,"action":"renew","process_name":"Evil"}')).toEqual({ runId: 7, action: "renew" });
  });
});

describe("openConsoleStream", () => {
  it("opens the console stream and passes on valid run_ready events only", () => {
    const onReady = vi.fn();
    openConsoleStream({ onReady, onStatus: vi.fn() });
    const [path, options] = events.openEventStream.mock.calls[0] as [string, { onEvent: (e: SseEvent) => void }];
    expect(path).toBe("/rpa/console/stream");
    options.onEvent({ id: null, event: "run_ready", data: '{"run_id":7,"action":"renew"}' });
    options.onEvent({ id: null, event: "run_ready", data: "{}" });
    options.onEvent({ id: null, event: "other", data: '{"run_id":8,"action":"renew"}' });
    expect(onReady.mock.calls).toEqual([[{ runId: 7, action: "renew" }]]);
  });
});

describe("console requests", () => {
  it("returns the config and the reservation as values", async () => {
    api.apiFetch.mockResolvedValue({ data: { processes: [] } });
    await expect(getConsoleConfig()).resolves.toEqual({ ok: true, value: { processes: [] } });
    await reserveRun(7);
    expect(api.apiFetch).toHaveBeenLastCalledWith("/rpa/console/runs/7/reserve", { method: "POST" });
  });

  it("returns a failure with its status and Arabic message", async () => {
    api.apiFetch.mockRejectedValue(new api.ApiError(409, "محجوز"));
    await expect(reserveRun(7)).resolves.toEqual({ ok: false, status: 409, message: "محجوز" });
    api.apiFetch.mockRejectedValue(new TypeError("x"));
    await expect(reserveRun(7)).resolves.toEqual({ ok: false, status: 0, message: "down" });
  });

  it("sends the run only while one executes", async () => {
    api.apiFetch.mockResolvedValue({ data: null });
    await expect(sendConsoleHeartbeat(null)).resolves.toBe("ok");
    expect((api.apiFetch.mock.calls[0][1] as RequestInit).body).toBe("{}");
    await sendConsoleHeartbeat(7);
    expect((api.apiFetch.mock.calls[1][1] as RequestInit).body).toBe('{"run_id":7}');
  });

  it("says stop only when the answer has stop_run=true for a reported run", async () => {
    const state = { state: "busy", last_seen_at: null };
    api.apiFetch.mockResolvedValue({ data: { ...state, stop_run: true } });
    await expect(sendConsoleHeartbeat(7)).resolves.toBe("stop");
    await expect(sendConsoleHeartbeat(null)).resolves.toBe("ok");
    for (const stop_run of [false, "true", 1, null, undefined]) {
      api.apiFetch.mockResolvedValue({ data: { ...state, stop_run } });
      await expect(sendConsoleHeartbeat(7), String(stop_run)).resolves.toBe("ok");
    }
  });

  it("says stop for ended_reason=cancelled, with or without stop_run, and not for the other reasons", async () => {
    const state = { state: "idle", last_seen_at: null };
    // What the platform sends for a cancelled run: both fields, one single "stop".
    api.apiFetch.mockResolvedValue({ data: { ...state, stop_run: true, ended_reason: "cancelled" } });
    await expect(sendConsoleHeartbeat(7)).resolves.toBe("stop");
    api.apiFetch.mockResolvedValue({ data: { ...state, stop_run: false, ended_reason: "cancelled" } });
    await expect(sendConsoleHeartbeat(7)).resolves.toBe("stop");
    await expect(sendConsoleHeartbeat(null)).resolves.toBe("ok"); // no run reported: nothing to stop
    for (const ended_reason of ["completed", null, undefined, "CANCELLED", true]) {
      api.apiFetch.mockResolvedValue({ data: { ...state, stop_run: false, ended_reason } });
      await expect(sendConsoleHeartbeat(7), String(ended_reason)).resolves.toBe("ok");
    }
    // stop_run is unchanged: a failed or expired run still stops by it.
    for (const ended_reason of ["failed", "expired"]) {
      api.apiFetch.mockResolvedValue({ data: { ...state, stop_run: true, ended_reason } });
      await expect(sendConsoleHeartbeat(7), ended_reason).resolves.toBe("stop");
    }
  });

  it("tells a run that is no longer this device's (404) from other failures", async () => {
    api.apiFetch.mockRejectedValue(new api.ApiError(404, "غير موجود"));
    await expect(sendConsoleHeartbeat(7)).resolves.toBe("notOwned");
    await expect(sendConsoleHeartbeat(null)).resolves.toBe("error");
    api.apiFetch.mockRejectedValue(new api.ApiError(500, "خطأ"));
    await expect(sendConsoleHeartbeat(7)).resolves.toBe("error");
  });
});
