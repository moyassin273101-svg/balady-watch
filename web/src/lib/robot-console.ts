import type { StreamStatus } from "./event-stream";
import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import {
  DEFAULT_HEARTBEAT_SECONDS,
  HISTORY_LIMIT,
  INITIAL_SNAPSHOT,
  isAllowedLaunch,
  OFFLINE_AFTER_MS,
  RESERVE_ATTEMPTS,
  RESERVE_RETRY_MS,
  RESERVE_TIMEOUT_MS,
  ROBOT_ANSWER_MS,
  within,
  type ConsoleDeps,
  type ConsoleError,
  type ConsoleHistoryItem,
  type ConsoleRun,
  type ConsoleSnapshot,
  type RunReady,
} from "./robot-console-state";
import type { ConsoleConfig } from "@/types";

/**
 * The robot PC's console (docs/features/robot-console.md): listen for ready runs, reserve
 * one, start its UiPath process through Robot JS, send heartbeats. One process at a time.
 * No React and no network here: everything it touches comes in as `ConsoleDeps`.
 *
 * An event is data: it names a run id only. The process started is the one the server's
 * reservation names, and only if the server's config allows it (`isAllowedLaunch`).
 * The launch block (the run's callback token) goes to Robot JS and is never kept here.
 */
export class RobotConsole {
  private snapshot: ConsoleSnapshot = INITIAL_SNAPSHOT;
  private readonly listeners = new Set<() => void>();
  private queue: RunReady[] = [];
  /** Runs this device could not start: not reserved again until the robot is checked again. */
  private readonly skipped = new Set<number>();
  private readonly attempts = new Map<number, number>();
  private taking: number | null = null;
  /** Runs whose start has not answered yet or whose job has not ended: nothing else starts. */
  private readonly open = new Set<number>();
  /** The platform no longer counts the current run as this device's: beats go without it. */
  private released = false;
  private stopped = true;
  /** Bumped by start() and stop(): what an older cycle was waiting for is dropped. */
  private cycle = 0;
  /** Robot JS checks asked so far: an answer to an older one is dropped. */
  private checks = 0;
  private closeStream: (() => void) | null = null;
  private timers: ReturnType<typeof setTimeout>[] = [];
  private beatTimer: ReturnType<typeof setInterval> | null = null;
  private offlineTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly deps: ConsoleDeps) {}

  getSnapshot = (): ConsoleSnapshot => this.snapshot;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };

  /** Load the config, open the stream, check the robot. A running job is kept across stop(). */
  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    void this.load(++this.cycle);
  }

  /** Stop listening, reserving and beating (the page was left). A started job runs on. */
  stop(): void {
    this.stopped = true;
    this.cycle += 1;
    this.closeStream?.();
    this.closeStream = null;
    this.stopBeats();
    for (const timer of this.timers) clearTimeout(timer);
    if (this.offlineTimer !== null) clearTimeout(this.offlineTimer);
    // `taking` and `open` stay: nothing else is reserved until they settle, also on return.
    [this.timers, this.offlineTimer, this.queue] = [[], null, []];
    this.attempts.clear();
    this.set({ connection: "connecting", streamError: null, waiting: 0 });
  }

  /** The retry and reconnect buttons: start again from the config. */
  restart(): void {
    this.stop();
    this.start();
  }

  /** «إعادة الفحص»: ask Robot JS again; skipped runs may be taken again. Not during a reserve or a start. */
  recheck(): void {
    if (!this.stopped && this.snapshot.config && this.taking === null) void this.checkRobot(this.cycle);
  }

  dismissError(): void {
    this.set({ error: null });
  }

  private now(): Date {
    return this.deps.now ? this.deps.now() : new Date();
  }

  private set(patch: Partial<ConsoleSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...patch };
    for (const listener of this.listeners) listener();
  }

  private async load(cycle: number): Promise<void> {
    this.set({ phase: "loading", configError: null });
    const config = await this.deps.getConfig();
    if (cycle !== this.cycle) return;
    if (!config.ok) {
      return this.set({ phase: "configError", configError: { status: config.status, message: config.message } });
    }
    this.set({ phase: "ready", config: config.value });
    void this.beat(cycle); // whatever Robot JS says: the platform knows the device, its silence shows
    this.closeStream = this.deps.openStream({
      onReady: (ready) => cycle === this.cycle && this.enqueue(ready),
      onStatus: (status, message) => cycle === this.cycle && this.onStream(status, message),
    });
    await this.checkRobot(cycle);
  }

  private async checkRobot(cycle: number): Promise<void> {
    const asked = ++this.checks;
    this.set({ robot: "checking" });
    const answer = this.deps.robot.check().catch((): RobotJsCheck => ({ status: "failed", names: [] }));
    // Robot JS may never answer (it waits for the consent): the page must not wait with it.
    const check = await within(answer, ROBOT_ANSWER_MS, null);
    if (cycle !== this.cycle || asked !== this.checks) return;
    if (!check) {
      this.stopBeats();
      return this.set({ robot: "noAnswer", notInstalled: [] });
    }
    const allowed = this.snapshot.config?.processes ?? [];
    const ok = check.status === "ok";
    this.set({ robot: check.status, notInstalled: ok ? allowed.filter((name) => !check.names.includes(name)) : [] });
    if (!ok) return this.stopBeats();
    this.skipped.clear();
    this.startBeats(cycle);
    this.pump();
  }

  private onStream(status: StreamStatus, message?: string): void {
    if (status === "reconnecting") {
      // The server ends the stream at the token's expiry: a quick reconnect is not an outage.
      // Armed once per outage: each failed attempt says "reconnecting" again.
      this.offlineTimer ??= setTimeout(() => this.set({ connection: "offline" }), OFFLINE_AFTER_MS);
      return;
    }
    if (this.offlineTimer !== null) clearTimeout(this.offlineTimer);
    this.offlineTimer = null;
    if (status === "live") return this.set({ connection: "listening", streamError: null });
    if (status === "connecting") return this.set({ connection: "connecting", streamError: null });
    this.set({ connection: "offline", streamError: message ?? "" });
  }

  private enqueue(ready: RunReady): void {
    const known =
      this.skipped.has(ready.runId) ||
      this.taking === ready.runId ||
      this.snapshot.current?.runId === ready.runId ||
      this.queue.some((item) => item.runId === ready.runId);
    if (known) return;
    this.queue.push(ready);
    this.set({ waiting: this.queue.length });
    this.pump();
  }

  /** Take the next ready run, if the device is free and able to start it. */
  private pump(): void {
    const { config, robot, current } = this.snapshot;
    const busy = this.taking !== null || this.open.size > 0 || current !== null;
    if (this.stopped || busy || robot !== "ok" || !config?.processes.length) return;
    const next = this.queue.shift();
    if (!next) return;
    this.taking = next.runId;
    this.set({ waiting: this.queue.length });
    // One run in flight, whatever happens to the page meanwhile: nothing else until it settles.
    const settled = this.take(next, config).catch(() => undefined);
    void settled.finally(() => {
      this.taking = null;
      this.pump();
    });
  }

  private async take(ready: RunReady, config: ConsoleConfig): Promise<void> {
    const noAnswer = { ok: false as const, status: 0, message: "" };
    const reserved = await within(this.deps.reserve(ready.runId), RESERVE_TIMEOUT_MS, noAnswer);
    if (!reserved.ok) return this.reserveFailed(ready, reserved.status, reserved.message);
    // The page was left meanwhile: nothing is started; the server releases the reservation.
    if (this.stopped) return;
    const { launch } = reserved.value;
    const process = launch.process_name;
    if (!isAllowedLaunch(config, launch)) return this.skip(ready.runId, { key: "notAllowed", process });
    const run = (): ConsoleRun => ({ ...ready, processName: process, startedAt: this.now() });
    const starting = this.deps.robot.start(launch).catch((): RobotJsStart => ({ outcome: "failed" }));
    const limit = Math.max(config.start_seconds, 1) * 1000; // the server releases the run then
    const started = await within<RobotJsStart | { outcome: "noAnswer" }>(starting, limit, { outcome: "noAnswer" });
    if (started.outcome === "started") return this.adopt(run(), started.finished);
    if (started.outcome === "noAnswer") this.awaitLate(ready.runId, run, starting);
    if (started.outcome === "missing" || started.outcome === "noAnswer") {
      this.set({ robot: started.outcome });
      this.stopBeats();
    }
    this.skip(ready.runId, { key: started.outcome, process });
  }

  /** A start with no answer in time may still start its job: until it answers, nothing else starts. */
  private awaitLate(runId: number, run: () => ConsoleRun, starting: Promise<RobotJsStart>): void {
    this.open.add(runId);
    this.set({ unanswered: runId });
    void starting.then((late) => {
      this.set({ unanswered: null });
      if (late.outcome === "started") this.adopt(run(), late.finished);
      else this.open.delete(runId);
      // Robot JS answers again: the check says how, resumes the beats and takes the next run.
      if (!this.stopped && this.taking === null) void this.checkRobot(this.cycle);
    });
  }

  /** A job started on this PC is followed to its end, by its run; one is the running process. */
  private adopt(run: ConsoleRun, finished: Promise<boolean>): void {
    this.open.add(run.runId);
    void finished.then((ok) => this.jobEnded(run, ok));
    if (this.snapshot.current) return;
    this.released = false;
    this.set({ current: run });
    if (!this.stopped) void this.beat(this.cycle);
  }

  /** The reservation is the server's to release (start timeout); this device leaves the run. */
  private skip(runId: number, error: Omit<ConsoleError, "run">): void {
    this.skipped.add(runId);
    this.set({ error: { ...error, run: runId } });
  }

  private reserveFailed(ready: RunReady, status: number, message: string): void {
    // 409 / 404: another device or the operator's browser took it, or it is gone. Not an error.
    if (status === 409 || status === 404 || this.stopped) return;
    const cycle = this.cycle;
    const tried = (this.attempts.get(ready.runId) ?? 0) + 1;
    const transient = status === 0 || status === 429 || status >= 500;
    if (transient && tried < RESERVE_ATTEMPTS) {
      this.attempts.set(ready.runId, tried);
      const timer = setTimeout(() => cycle === this.cycle && this.enqueue(ready), RESERVE_RETRY_MS);
      this.timers.push(timer);
      return;
    }
    this.attempts.delete(ready.runId);
    // 403 is for good: not asked again. Otherwise the next stream connection sends it again.
    if (status === 403) this.skipped.add(ready.runId);
    this.set({ error: { key: "reserve", run: ready.runId, detail: message } });
  }

  /** Runs for a job of any cycle: the PC is free again even if the page was left meanwhile. */
  private jobEnded(run: ConsoleRun, ok: boolean): void {
    this.open.delete(run.runId);
    const item: ConsoleHistoryItem = { ...run, endedAt: this.now(), outcome: ok ? "finished" : "faulted" };
    const patch: Partial<ConsoleSnapshot> = {
      // Only the job the page shows is cleared: an older one ending must not free the PC.
      current: this.snapshot.current?.runId === run.runId ? null : this.snapshot.current,
      history: [item, ...this.snapshot.history].slice(0, HISTORY_LIMIT),
    };
    if (!ok) patch.error = { key: "faulted", run: run.runId, process: run.processName };
    this.set(patch);
    if (this.stopped) return;
    void this.beat(this.cycle);
    this.pump();
  }

  private startBeats(cycle: number): void {
    this.stopBeats();
    const seconds = this.snapshot.config?.heartbeat_seconds ?? 0;
    const every = seconds > 0 ? seconds : DEFAULT_HEARTBEAT_SECONDS;
    this.beatTimer = setInterval(() => void this.beat(cycle), every * 1000);
    void this.beat(cycle);
  }

  private stopBeats(): void {
    if (this.beatTimer !== null) clearInterval(this.beatTimer);
    this.beatTimer = null;
  }

  private async beat(cycle: number): Promise<void> {
    const run = this.released ? null : this.snapshot.current;
    const outcome = await this.deps.heartbeat(run ? run.runId : null).catch(() => "error" as const);
    if (cycle !== this.cycle) return;
    if (outcome === "ok") return this.set({ lastHeartbeatAt: this.now(), heartbeatFailed: false });
    if (outcome === "error" || !run) return this.set({ heartbeatFailed: true });
    // The platform released the run (start timeout): say so, and beat as idle from now on.
    if (this.snapshot.current?.runId === run.runId) {
      this.released = true;
      this.set({ error: { key: "released", run: run.runId, process: run.processName } });
    }
    await this.beat(cycle);
  }
}
