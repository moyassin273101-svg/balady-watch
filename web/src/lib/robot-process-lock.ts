"use client";

/**
 * One job of a robot process per device, not only per tab. lib/robot-js.ts keeps one job of
 * a process per tab; two tabs of one browser share the local robot, so the tab that starts a
 * process also holds a Web Lock named after it until the job ends. The browser frees the
 * lock by itself when the tab closes or reloads.
 *
 * The tab that starts a job for a run from the run's card holds a second lock, named after
 * the run, until that job ends: it tells the other tabs which run is followed, where the
 * process's lock only says that some job of the process runs (lib/robot-previous-session.ts).
 *
 * Only this browser profile is covered: another browser or another PC is the platform's to
 * refuse. Where Web Locks is missing (an insecure context, an old browser) nothing is
 * locked and the per-tab rule alone applies, as before.
 */
const PREFIX = "balady-watch:robot-process:";
const RUN_PREFIX = "balady-watch:robot-run:";

export interface ProcessLock {
  /** Free the process for the other tabs: when the job ended, or nothing was started. */
  release: () => void;
}

const NO_LOCK: ProcessLock = { release: () => undefined };

function lockManager(): LockManager | null {
  if (typeof navigator === "undefined") return null;
  const locks: LockManager | undefined = navigator.locks;
  return locks ?? null;
}

/**
 * Take the named lock without waiting. Null: another tab holds it. A lock that does nothing
 * when Web Locks is missing or refuses.
 */
function acquire(name: string): Promise<ProcessLock | null> {
  const locks = lockManager();
  if (locks === null) return Promise.resolve(NO_LOCK);
  return new Promise((resolve) => {
    // The lock is held for as long as the callback's promise is pending.
    const held = (lock: Lock | null): Promise<void> | undefined => {
      if (lock === null) return void resolve(null);
      return new Promise<void>((release) => resolve({ release }));
    };
    // A refusal after the lock was granted finds the promise settled and changes nothing.
    Promise.resolve()
      .then(() => locks.request(name, { ifAvailable: true }, held))
      .catch(() => resolve(NO_LOCK));
  });
}

/** Take the process's lock. Null: another tab holds it, so the process must not be started here. */
export function acquireProcessLock(processName: string): Promise<ProcessLock | null> {
  return acquire(PREFIX + processName);
}

/** Take the run's lock. Null: another tab follows a job of this very run. */
export function acquireRunLock(runId: number): Promise<ProcessLock | null> {
  return acquire(RUN_PREFIX + String(runId));
}

/** Does a tab of this browser (this one included) hold the run's lock right now? Null: cannot be known. */
export async function isRunLockHeld(runId: number): Promise<boolean | null> {
  const locks = lockManager();
  if (locks === null) return null;
  try {
    const { held = [] } = await locks.query();
    return held.some((lock) => lock.name === RUN_PREFIX + String(runId));
  } catch {
    return null;
  }
}
