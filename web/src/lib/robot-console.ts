import type { StreamStatus } from "./event-stream";
import type { RobotJsCheck, RobotJsStart } from "./robot-js";
import {
  askToStop,
  beatMs,
  connectionPatch,
  endedPatch,
  INITIAL_SNAPSHOT,
  isAllowedLaunch,
  OFFLINE_AFTER_MS,
  RESERVE_ATTEMPTS,
  RESERVE_RETRY_MS,
  RESERVE_TIMEOUT_MS,
  ROBOT_ANSWER_MS,
  STOP_SETTLE_MS,
  Timer,
  within,
  type ConsoleDeps,
  type ConsoleError,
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
  /** Runs the platform said to stop, with how their job ended since (null: not yet): stopRun records them, once. */
  private readonly stopping = new Map<number, boolean | null>();
  private stopped = true;
  /** Bumped by start() and stop(): what an older cycle was waiting for is dropped. */
  private cycle = 0;
  /** Robot JS checks asked so far: an answer to an older one is dropped. */
  private checks = 0;
  private closeStream: (() => void) | null = null;
  private timers: ReturnType<typeof setTimeout>[] = [];
  private readonly beats = new Timer();
  private readonly offline = new Timer();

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
    this.beats.stop();
    for (const timer of this.timers) clearTimeout(timer);
    this.offline.stop();
    // `taking` and `open` stay: nothing else is reserved until they settle, also on return.
    [this.timers, this.queue] = [[], []];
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

  private readonly now = (): Date => this.deps.now?.() ?? new Date();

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
      this.beats.stop();
      return this.set({ robot: "noAnswer", notInstalled: [] });
    }
    const allowed = this.snapshot.config?.processes ?? [];
    const ok = check.status === "ok";
    this.set({ robot: check.status, notInstalled: ok ? allowed.filter((name) => !check.names.includes(name)) : [] });
    if (!ok) return this.beats.stop();
    this.skipped.clear();
    this.beats.every(beatMs(this.snapshot.config), () => void this.beat(cycle));
    void this.beat(cycle);
    this.pump();
  }

  private onStream(status: StreamStatus, message?: string): void {
    // The server ends the stream at the token's expiry: a quick reconnect is not an outage.
    // Armed once per outage: each failed attempt says "reconnecting" again.
    const offline = (): void => this.set({ connection: "offline" });
    if (status === "reconnecting") return this.offline.once(OFFLINE_AFTER_MS, offline);
    this.offline.stop();
    this.set(connectionPatch(status, message));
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
      this.beats.stop();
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
    if (this.stopping.has(run.runId)) return void (this.stopping.set(run.runId, ok), this.pump()); // stopRun's
    this.free(endedPatch(this.snapshot, run, ok ? "finished" : "faulted", this.now()));
  }

  /** The platform ended the run the page shows (never another: a late answer for an older run is dropped): stop it. */
  private async stopRun(run: ConsoleRun): Promise<void> {
    if (this.snapshot.current?.runId !== run.runId || this.stopping.has(run.runId)) return;
    this.stopping.set(run.runId, null);
    const over = (): boolean => this.stopping.get(run.runId) !== null; // its job ended on its own
    const failed = (): void => this.set({ error: { key: "stopFailed", run: run.runId, process: run.processName } });
    const stopped = await askToStop(() => this.deps.robot.stop(run.processName), over, failed);
    const ended = this.stopping.get(run.runId) ?? null;
    // The stopped job may need a moment to end: nothing else starts until it does, or for this long.
    if (ended === null) setTimeout(() => (this.open.delete(run.runId), this.pump()), STOP_SETTLE_MS);
    this.free(endedPatch(this.snapshot, run, ended ? "finished" : stopped ? "stopped" : "faulted", this.now()));
  }

  /** A run left the device: show it, say idle to the platform and take the next one. */
  private free(patch: Partial<ConsoleSnapshot>): void {
    this.set(patch);
    if (this.stopped) return;
    void this.beat(this.cycle);
    this.pump();
  }

  private async beat(cycle: number): Promise<void> {
    const run = this.released ? null : this.snapshot.current;
    const outcome = await this.deps.heartbeat(run ? run.runId : null).catch(() => "error" as const);
    if (cycle !== this.cycle) return;
    if (outcome === "ok" || outcome === "stop") {
      this.set({ lastHeartbeatAt: this.now(), heartbeatFailed: false });
      return outcome === "stop" && run ? this.stopRun(run) : undefined;
    }
    if (outcome === "error" || !run) return this.set({ heartbeatFailed: true });
    // The platform released the run (start timeout): say so, and beat as idle from now on.
    if (this.snapshot.current?.runId === run.runId) {
      this.released = true;
      this.set({ error: { key: "released", run: run.runId, process: run.processName } });
    }
    await this.beat(cycle);
  }
}
