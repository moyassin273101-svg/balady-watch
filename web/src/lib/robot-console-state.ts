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
  outcome: "finished" | "faulted";
}

/** i18n key under `robotConsole.error`, its values, and the API's own Arabic text if any. */
export interface ConsoleError {
  key: "missing" | "noAnswer" | "processMissing" | "failed" | "notAllowed" | "reserve" | "faulted" | "released";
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

export interface ConsoleDeps {
  getConfig: () => Promise<ApiResult<ConsoleConfig>>;
  reserve: (runId: number) => Promise<ApiResult<ConsoleReservation>>;
  heartbeat: (runId: number | null) => Promise<"ok" | "notOwned" | "error">;
  openStream: (handlers: {
    onReady: (ready: RunReady) => void;
    onStatus: (status: StreamStatus, message?: string) => void;
  }) => () => void;
  robot: { check: () => Promise<RobotJsCheck>; start: (launch: RobotLaunch) => Promise<RobotJsStart> };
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

/** `promise`'s value, or `fallback` if it has not settled after `ms` (its late value is the caller's). */
export function within<T>(promise: Promise<T>, ms: number, fallback: T): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(fallback), ms);
    const done = (): void => clearTimeout(timer);
    promise.then(resolve, reject).finally(done);
  });
}
