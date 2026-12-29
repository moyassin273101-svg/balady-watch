import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import type { StreamStatus } from "./event-stream";
import type { ConsoleConfig, ConsoleReservation, RobotLaunch } from "@/types";

/** What the robot console (lib/robot-console.ts) shows, needs and is limited by. */
export type ApiResult<T> = { ok: true; value: T } | { ok: false; status: number; message: string };

export interface RunReady {
  runId: number;
  action: string;
}

export interface ConsoleRun extends RunReady {
  processName: string;
  startedAt: Date;
}

export interface ConsoleHistoryItem extends ConsoleRun {
  endedAt: Date;
  /** "stopped": the platform ended the run and this device stopped its process. */
  outcome: "finished" | "faulted" | "stopped";
}

/** i18n key under `robotConsole.error`, its values, and the API's own Arabic text if any. */
export interface ConsoleError {
  key:
    | ("missing" | "noAnswer" | "processMissing" | "busy" | "failed" | "notAllowed" | "reserve")
    | ("faulted" | "released" | "stopped" | "stopFailed");
  run: number;
  process?: string;
  detail?: string;
}

export type Connection = "connecting" | "listening" | "offline";
/** "noAnswer": Robot JS did not answer in time (often: it waits for the operator's consent). */
export type RobotState = "checking" | "noAnswer" | RobotJsCheck["status"];

export interface ConsoleSnapshot {
  phase: "loading" | "configError" | "ready";
  config: ConsoleConfig | null;
  /** The failed config request: its HTTP status (403: no permission) and Arabic message. */
  configError: { status: number; message: string } | null;
  connection: Connection;
  /** The stream stopped for good (session ended, refused): shown with a reconnect button. */
  streamError: string | null;
  robot: RobotState;
  /** Allowed processes that are not published on this PC. */
  notInstalled: string[];
  current: ConsoleRun | null;
  /** The run whose start Robot JS has not answered yet: nothing else starts meanwhile. */
  unanswered: number | null;
  waiting: number;
  lastHeartbeatAt: Date | null;
  heartbeatFailed: boolean;
  error: ConsoleError | null;
  history: ConsoleHistoryItem[];
}

/** A heartbeat's answer. "notOwned": the run is not this device's any more. "stop": stop its process. */
export type BeatOutcome = "ok" | "notOwned" | "stop" | "error";

export interface ConsoleDeps {
  getConfig: () => Promise<ApiResult<ConsoleConfig>>;
  reserve: (runId: number) => Promise<ApiResult<ConsoleReservation>>;
  heartbeat: (runId: number | null) => Promise<BeatOutcome>;
  openStream: (handlers: {
    onReady: (ready: RunReady) => void;
    onStatus: (status: StreamStatus, message?: string) => void;
  }) => () => void;
  robot: {
    check: () => Promise<RobotJsCheck>;
    start: (launch: RobotLaunch) => Promise<RobotJsStart>;
    /** Stop the named process started here; false when the robot did not take the stop. */
    stop: (processName: string) => Promise<boolean>;
  };
  now?: () => Date;
}

export const HISTORY_LIMIT = 10;
/** A reserve that failed for the network or the server is tried again this often, this many times. */
export const RESERVE_RETRY_MS = 5000;
export const RESERVE_ATTEMPTS = 3;
/** A dropped stream reconnects on its own: "offline" is shown only if it lasts this long. */
export const OFFLINE_AFTER_MS = 5000;
/** Robot JS is given this long to answer a check; a reserve this long to come back. */
export const ROBOT_ANSWER_MS = 20_000;
export const RESERVE_TIMEOUT_MS = 30_000;
export const DEFAULT_HEARTBEAT_SECONDS = 30;
/** A stop the robot did not take is asked again this often, whatever the heartbeats answer. */
export const STOP_RETRY_MS = 10_000;
/** After the robot took a stop, nothing else starts until the job ends, or for this long. */
export const STOP_SETTLE_MS = 10_000;

export const INITIAL_SNAPSHOT: ConsoleSnapshot = {
  phase: "loading",
  config: null,
  configError: null,
  connection: "connecting",
  streamError: null,
  robot: "checking",
  notInstalled: [],
  current: null,
  unanswered: null,
  waiting: 0,
  lastHeartbeatAt: null,
  heartbeatFailed: false,
  error: null,
  history: [],
};

/** The allow-list: a UiPath launch whose process the server's config names. */
export function isAllowedLaunch(config: Pick<ConsoleConfig, "processes">, launch: RobotLaunch): boolean {
  return launch.provider === "uipath" && config.processes.includes(launch.process_name);
}

/** A run that left the device: off the screen if it is the one shown, first in the history. */
export function endedPatch(
  snapshot: ConsoleSnapshot,
  run: ConsoleRun,
  outcome: ConsoleHistoryItem["outcome"],
  endedAt: Date,
): Partial<ConsoleSnapshot> {
  const patch: Partial<ConsoleSnapshot> = {
    // Only the job the page shows is cleared: an older one ending must not free the PC.
    current: snapshot.current?.runId === run.runId ? null : snapshot.current,
    history: [{ ...run, endedAt, outcome }, ...snapshot.history].slice(0, HISTORY_LIMIT),
  };
  if (outcome !== "finished") patch.error = { key: outcome, run: run.runId, process: run.processName };
  return patch;
}

/** The time between two heartbeats: the config's, or the default when it names none. */
export function beatMs(config: ConsoleConfig | null): number {
  const seconds = config?.heartbeat_seconds ?? 0;
  return (seconds > 0 ? seconds : DEFAULT_HEARTBEAT_SECONDS) * 1000;
}

/** What a stream status other than "reconnecting" shows; `message`: why it stopped for good. */
export function connectionPatch(status: StreamStatus, message?: string): Partial<ConsoleSnapshot> {
  if (status === "live") return { connection: "listening", streamError: null };
  if (status === "connecting") return { connection: "connecting", streamError: null };
  return { connection: "offline", streamError: message ?? "" };
}

/**
 * Ask the robot to stop until it takes the stop (true) or the job is `over` on its own
 * (false). An attempt with no answer in ROBOT_ANSWER_MS counts as `failed`, like a refusal.
 */
export async function askToStop(
  stop: () => Promise<boolean>,
  over: () => boolean,
  failed: () => void,
): Promise<boolean> {
  while (!over()) {
    if (await within(stop().catch(() => false), ROBOT_ANSWER_MS, false)) return true;
    if (over()) break;
    failed();
    await new Promise((resolve) => setTimeout(resolve, STOP_RETRY_MS));
  }
  return false;
}

/** One timer, repeating (the heartbeats) or single (the offline notice), stopped as a whole. */
export class Timer {
  private cancel: (() => void) | null = null;

  every(ms: number, tick: () => void): void {
    this.stop();
    const id = setInterval(tick, ms);
    this.cancel = () => clearInterval(id);
  }

  /** Armed once: until stop(), another call changes nothing, also after it fired. */
  once(ms: number, fire: () => void): void {
    if (this.cancel) return;
    const id = setTimeout(fire, ms);
    this.cancel = () => clearTimeout(id);
  }

  stop(): void {
    this.cancel?.();
    this.cancel = null;
  }
}

/** `promise`'s value, or `fallback` if it has not settled after `ms` (its late value is the caller's). */
export function within<T>(promise: Promise<T>, ms: number, fallback: T): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(fallback), ms);
    const done = (): void => clearTimeout(timer);
    promise.then(resolve, reject).finally(done);
  });
}
