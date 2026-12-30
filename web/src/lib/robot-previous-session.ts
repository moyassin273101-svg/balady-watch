"use client";

import { acquireRunLock, isRunLockHeld, type ProcessLock } from "./robot-process-lock";

/**
 * The jobs this browser started from a run's card («تشغيل على جهازي») that had not ended
 * when last seen. Each has its own localStorage entry, named after the run and holding the
 * process name and the time: never a token, and nothing that could stop a job. One entry
 * per run, written and removed whole, so two tabs never overwrite each other's record.
 *
 * The tab that follows a run's job also holds the run's Web Lock (lib/robot-process-lock.ts)
 * from before the start until the job ended. That lock, not the record, tells another tab
 * that the run is followed; the browser frees it when the tab closes or reloads.
 *
 * A tab that is closed or reloaded forgets the job it started while the robot may go on.
 * The next page that loads finds the record with no tab holding the run's lock, and tells
 * the operator to check the robot PC and stop the robot there. Nothing is stopped from
 * here: without the job's handle a stop by process name could reach another run's job.
 *
 * A record stays for as long as a tab follows its job, however long that is and however
 * many there are. Only a record no tab follows goes by age.
 */
const PREFIX = "balady-watch:robot-launched-job:";
/** A record no tab follows and that nobody dismissed says nothing any more after this long. */
export const MAX_AGE_MS = 24 * 60 * 60 * 1000;

interface LaunchedJob {
  runId: number;
  processName: string;
  at: number;
}

const NONE: readonly number[] = [];
/** Runs whose job this page instance follows (it wrote their record). */
const followedHere = new Set<number>();
/** The run locks this page holds, by run id. */
const runLocks = new Map<number, ProcessLock>();
/** Runs of a previous session whose robot may still run, as the notice shows them. */
let previous: readonly number[] = NONE;
const listeners = new Set<() => void>();

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : (window.localStorage ?? null);
  } catch {
    return null; // storage blocked by the browser
  }
}

/** The record under the key, or null when it is not one. Storage is never trusted. */
function parse(key: string, value: string | null): LaunchedJob | null {
  try {
    const suffix = key.slice(PREFIX.length);
    const runId = Number(suffix);
    const { processName, at } = JSON.parse(value ?? "null") as Record<string, unknown>;
    // The key is the run id as this module writes it: "1e3" or "" is not a record of run 1000 or 0.
    if (!Number.isSafeInteger(runId) || String(runId) !== suffix) return null;
    if (typeof processName !== "string" || typeof at !== "number") return null;
    return { runId, processName, at };
  } catch {
    return null;
  }
}

/** Every well-formed record, oldest first. An entry of ours that is not a record is removed. */
function readAll(): LaunchedJob[] {
  const jobs: LaunchedJob[] = [];
  try {
    const store = storage();
    if (store === null) return jobs;
    const keys: string[] = [];
    for (let index = 0; index < store.length; index += 1) {
      const key = store.key(index);
      if (key?.startsWith(PREFIX)) keys.push(key);
    }
    for (const key of keys) {
      const job = parse(key, store.getItem(key));
      if (job === null) store.removeItem(key);
      else jobs.push(job);
    }
  } catch {
    // Storage blocked: there is then no notice after a reload, and nothing else changes.
  }
  return jobs.sort((a, b) => a.at - b.at || a.runId - b.runId);
}

function hasRecord(runId: number): boolean {
  try {
    return (storage()?.getItem(PREFIX + String(runId)) ?? null) !== null;
  } catch {
    return false;
  }
}

function removeRecord(runId: number): void {
  try {
    storage()?.removeItem(PREFIX + String(runId));
  } catch {
    // Storage blocked: nothing to remove.
  }
}

function show(runs: readonly number[]): void {
  const same = runs.length === previous.length && runs.every((run, index) => run === previous[index]);
  if (same) return;
  previous = runs.length === 0 ? NONE : runs;
  for (const listener of [...listeners]) listener();
}

/**
 * Before a run's job is started here (lib/robot-launch.ts): take the run's lock, so that
 * the other tabs see the run as followed from the first moment. False: another tab holds it
 * and follows the run, so nothing may be started or cancelled for it here. Held already by
 * this tab, or no Web Locks: true, and nothing changes.
 */
export async function claimRun(runId: number): Promise<boolean> {
  if (runLocks.has(runId)) return true;
  const lock = await acquireRunLock(runId);
  if (lock === null) return false;
  if (runLocks.has(runId)) lock.release();
  else runLocks.set(runId, lock);
  return true;
}

/** No job of the run is followed here (nothing started, or it ended): the run's lock goes. */
export function releaseRun(runId: number): void {
  runLocks.get(runId)?.release();
  runLocks.delete(runId);
}

/** This tab started a job for the run and follows it (lib/robot-session.ts). */
export function rememberLaunchedJob(runId: number, processName: string, now: number = Date.now()): void {
  followedHere.add(runId);
  try {
    storage()?.setItem(PREFIX + String(runId), JSON.stringify({ processName, at: now }));
  } catch {
    // Storage full or blocked: there is then no notice after a reload, and nothing else changes.
  }
  show(previous.filter((run) => run !== runId));
}

/** The run's job ended, or the operator has read the notice: the record and the lock go. */
export function forgetLaunchedJob(runId: number): void {
  followedHere.delete(runId);
  releaseRun(runId);
  removeRecord(runId);
  show(previous.filter((run) => run !== runId));
}

/**
 * On page load: which recorded jobs does no tab follow any more? Not the ones this page
 * follows, and not the ones whose run lock a tab of the browser holds. Where that cannot be
 * known the run is listed: a notice too many asks for a look at the robot PC, a missing one
 * hides a robot left running. A record that went while the locks were asked about (its job
 * ended in its tab, the notice was dismissed in another) is not listed.
 */
export async function checkPreviousSession(now: number = Date.now()): Promise<void> {
  const left: number[] = [];
  for (const job of readAll()) {
    if (followedHere.has(job.runId) || (await isRunLockHeld(job.runId)) === true) continue;
    if (now - job.at < MAX_AGE_MS) left.push(job.runId);
    else if (!followedHere.has(job.runId)) removeRecord(job.runId);
  }
  // In one task with the notice: what is listed is still recorded and still not followed here.
  show(left.filter((runId) => !followedHere.has(runId) && hasRecord(runId)));
}

/**
 * Does another tab of this browser follow a job started for the run? True when a tab other
 * than this one holds the run's lock. This page's own jobs are lib/robot-session.ts's to
 * answer (`followsJobOf`). Unknown counts as no: the platform decides then, as before.
 */
export async function isFollowedElsewhere(runId: number): Promise<boolean> {
  if (runLocks.has(runId) || followedHere.has(runId)) return false;
  return (await isRunLockHeld(runId)) === true && !runLocks.has(runId);
}

/** The operator has checked the robot PC: the notice and its records go. */
export function dismissPreviousSession(): void {
  for (const runId of previous) forgetLaunchedJob(runId);
}

export function getPreviousSessionRuns(): readonly number[] {
  return previous;
}

export function subscribePreviousSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
