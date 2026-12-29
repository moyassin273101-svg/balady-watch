"use client";

import * as z from "zod";

import { ApiError, apiFetch, SERVER_DOWN_MESSAGE } from "./api";
import { openEventStream, type StreamStatus } from "./event-stream";
import type { ApiResult, BeatOutcome, RunReady } from "./robot-console-state";
import type { ConsoleConfig, ConsoleReservation } from "@/types";

/**
 * The robot PC's console API (docs/features/robot-console.md): config, the stream of ready
 * runs, reserve and heartbeat. Failures come back as values with the API's Arabic message:
 * the console decides what a 409 or a 404 means.
 */
const STREAM_PATH = "/rpa/console/stream";

/** `data` of the stream's `run_ready` event (ConsoleRunReady): ids and the action only. */
const zRunReady = z.object({ run_id: z.int().gte(1).lte(2147483647), action: z.string().max(100) });

/**
 * The heartbeat's answer (ConsoleState) when it tells the device to stop the run it
 * reported: `stop_run`, or the reason `ended_reason: "cancelled"` (the platform sends both
 * for a cancelled run; either one is the same single stop).
 */
const zStopRun = z.union([
  z.object({ stop_run: z.literal(true) }),
  z.object({ ended_reason: z.literal("cancelled") }),
]);

async function result<T>(call: () => Promise<{ data: T }>): Promise<ApiResult<T>> {
  try {
    return { ok: true, value: (await call()).data };
  } catch (cause) {
    if (cause instanceof ApiError) return { ok: false, status: cause.status, message: cause.message };
    return { ok: false, status: 0, message: SERVER_DOWN_MESSAGE };
  }
}

/** GET /rpa/console/config: the processes this device may start and its timings. */
export function getConsoleConfig(): Promise<ApiResult<ConsoleConfig>> {
  return result(() => apiFetch<ConsoleConfig>("/rpa/console/config"));
}

/** POST /rpa/console/runs/{id}/reserve: the run's launch block (its own callback token, once). */
export function reserveRun(runId: number): Promise<ApiResult<ConsoleReservation>> {
  return result(() => apiFetch<ConsoleReservation>(`/rpa/console/runs/${runId}/reserve`, { method: "POST" }));
}

/**
 * POST /rpa/console/heartbeat, with the run the device executes (null when idle).
 * "notOwned": the run is no longer this device's (404), so the beat was not counted.
 * "stop": the answer's `stop_run` is true for that run (cancelled, failed or expired), or
 * its `ended_reason` is "cancelled". A completed run (`ended_reason: "completed"`) is "ok".
 */
export async function sendConsoleHeartbeat(runId: number | null): Promise<BeatOutcome> {
  const sent = await result(() =>
    apiFetch<unknown>("/rpa/console/heartbeat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(runId === null ? {} : { run_id: runId }),
    }),
  );
  if (sent.ok) return runId !== null && zStopRun.safeParse(sent.value).success ? "stop" : "ok";
  return sent.status === 404 && runId !== null ? "notOwned" : "error";
}

/** A `run_ready` event's data, or null when it is not the contract's shape (then ignored). */
export function parseRunReady(data: string): RunReady | null {
  try {
    const parsed = zRunReady.safeParse(JSON.parse(data));
    return parsed.success ? { runId: parsed.data.run_id, action: parsed.data.action } : null;
  } catch {
    return null;
  }
}

/** Open GET /rpa/console/stream; any event other than a valid `run_ready` is ignored. */
export function openConsoleStream(handlers: {
  onReady: (ready: RunReady) => void;
  onStatus: (status: StreamStatus, message?: string) => void;
}): () => void {
  return openEventStream(STREAM_PATH, {
    onStatus: handlers.onStatus,
    onEvent: (event) => {
      if (event.event !== "run_ready") return;
      const ready = parseRunReady(event.data);
      if (ready) handlers.onReady(ready);
    },
  });
}
