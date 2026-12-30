"use client";

import { isProcessLockHeld } from "./robot-process-lock";

/**
 * The jobs this browser started from a run's card («تشغيل على جهازي») that had not ended
 * when last seen, kept in localStorage: the run id, the process name and the time. Never a
 * token, and nothing that could stop a job.
 *
 * A tab that is closed or reloaded forgets the job it started while the robot may go on.
 * The next page that loads finds the record with no tab following the job, and tells the
 * operator to check the robot PC or cancel the run. Nothing is stopped from here: without
 * the job's handle a stop by process name could reach another run's job.
 */
const KEY = "balady-watch:robot-launched-jobs";
/** At most this many records, the newest. */
export const MAX_RECORDS = 5;
/** A record older than this says nothing any more. */
export const MAX_AGE_MS = 4 * 60 * 60 * 1000;

interface LaunchedJob {
  runId: number;
  processName: string;
  at: number;
}

const NONE: readonly number[] = [];
/** Runs whose job this page instance follows (it wrote their record). */
const followedHere = new Set<number>();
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

function isRecord(value: unknown): value is LaunchedJob {
  if (typeof value !== "object" || value === null) return false;
  const { runId, processName, at } = value as Record<string, unknown>;
  return Number.isSafeInteger(runId) && typeof processName === "string" && typeof at === "number";
}

/** The stored records that are well-formed and not too old. Storage is never trusted. */
function read(now: number): LaunchedJob[] {
  try {
    const parsed: unknown = JSON.parse(storage()?.getItem(KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isRecord).filter((job) => now - job.at < MAX_AGE_MS);
  } catch {
    return [];
  }
}

function write(jobs: LaunchedJob[]): void {
  try {
    if (jobs.length === 0) storage()?.removeItem(KEY);
    else storage()?.setItem(KEY, JSON.stringify(jobs.slice(-MAX_RECORDS)));
  } catch {
    // Storage full or blocked: there is then no notice after a reload, and nothing else changes.
  }
}

function show(runs: readonly number[]): void {
  const same = runs.length === previous.length && runs.every((run, index) => run === previous[index]);
  if (same) return;
  previous = runs.length === 0 ? NONE : runs;
  for (const listener of [...listeners]) listener();
}

/** This tab started a job for the run and follows it (lib/robot-session.ts). */
export function rememberLaunchedJob(runId: number, processName: string, now: number = Date.now()): void {
  followedHere.add(runId);
  write([...read(now).filter((job) => job.runId !== runId), { runId, processName, at: now }]);
  show(previous.filter((run) => run !== runId));
}

/** The run's job ended, or the operator has read the notice: the record goes. */
export function forgetLaunchedJob(runId: number, now: number = Date.now()): void {
  followedHere.delete(runId);
  const jobs = read(now);
  if (jobs.some((job) => job.runId === runId)) write(jobs.filter((job) => job.runId !== runId));
  show(previous.filter((run) => run !== runId));
}

/**
 * On page load: which recorded jobs does no tab follow any more? Not the ones this page
 * follows, and not the ones whose process another tab of the browser still holds (its Web
 * Lock, lib/robot-process-lock.ts). Where that cannot be known the run is listed: a notice
 * too many asks for a look at the robot PC, a missing one hides a robot left running.
 */
export async function checkPreviousSession(now: number = Date.now()): Promise<void> {
  const left: number[] = [];
  for (const job of read(now)) {
    if (followedHere.has(job.runId)) continue;
    if ((await isProcessLockHeld(job.processName)) === true) continue;
    // Launched again from this page while the lock was asked about: it is followed now.
    if (!followedHere.has(job.runId)) left.push(job.runId);
  }
  show(left);
}

/**
 * Does another tab of this browser follow the job started for the run? True when the
 * browser's record names the run and a tab holds its process's lock. This page's own jobs
 * are lib/robot-session.ts's to answer (`followsJobOf`). Unknown counts as no: the platform
 * decides then, as before.
 */
export async function isFollowedElsewhere(runId: number, now: number = Date.now()): Promise<boolean> {
  if (followedHere.has(runId)) return false;
  const job = read(now).find((candidate) => candidate.runId === runId);
  return job !== undefined && (await isProcessLockHeld(job.processName)) === true;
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
