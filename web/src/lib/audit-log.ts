import { apiTime, parseApiDate } from "@/lib/datetime";
import type { AuditEntryOut } from "@/types";

/**
 * The activity log («سجل الأحداث»): GET /admin/audit-log, newest first, paged by cursor.
 *
 * The API takes only `limit` and `cursor` today, so the filters below run in the browser over
 * the entries loaded so far. Planned server filters (requested from the backend) take the same
 * names, so moving them to the query changes only `use-audit-log.ts`.
 */
export const AUDIT_PAGE_SIZE = 200;
export const OUTCOMES = ["success", "denied", "failed"] as const;
export type AuditOutcome = (typeof OUTCOMES)[number];

export interface AuditFilters {
  /** Free text over user, action, entity, entity id and request id. */
  q: string;
  actor: string;
  action: string;
  outcome: AuditOutcome | "";
  /** YYYY-MM-DD, inclusive, Riyadh days (times are shown in Riyadh time). */
  from: string;
  to: string;
}

export const NO_FILTERS: AuditFilters = { q: "", actor: "", action: "", outcome: "", from: "", to: "" };

/** Riyadh is UTC+3 all year (no daylight saving). */
const RIYADH_OFFSET_MS = 3 * 60 * 60 * 1000;

/** Start of a YYYY-MM-DD day in Riyadh (ms since the epoch), or null for an empty or bad value. */
export function dayStart(day: string): number | null {
  const utcMidnight = parseApiDate(day);
  return utcMidnight ? utcMidnight.getTime() - RIYADH_OFFSET_MS : null;
}

function dayEnd(day: string): number | null {
  const start = dayStart(day);
  return start === null ? null : start + 24 * 60 * 60 * 1000;
}

export function isFiltered(filters: AuditFilters): boolean {
  return Object.values(filters).some((value) => value !== "");
}

export function matchesAudit(entry: AuditEntryOut, filters: AuditFilters): boolean {
  if (filters.actor && entry.actor !== filters.actor) return false;
  if (filters.action && entry.action !== filters.action) return false;
  if (filters.outcome && entry.outcome !== filters.outcome) return false;
  const at = apiTime(entry.at);
  const from = dayStart(filters.from);
  const to = dayEnd(filters.to);
  if (at !== null && from !== null && at < from) return false;
  if (at !== null && to !== null && at >= to) return false;
  const q = filters.q.trim().toLowerCase();
  if (!q) return true;
  return [entry.actor, entry.action, entry.entity, entry.entity_id ?? "", entry.request_id ?? ""]
    .some((field) => field.toLowerCase().includes(q));
}

/** The sorted distinct values of a field among the loaded entries (the filter choices). */
export function distinctValues(entries: readonly AuditEntryOut[], field: "actor" | "action"): string[] {
  return [...new Set(entries.map((entry) => entry[field]))].sort();
}

/**
 * True when older pages cannot match the date filter: the oldest loaded entry is already
 * before `from` (the log is newest first).
 */
export function pastFrom(entries: readonly AuditEntryOut[], from: string): boolean {
  const start = dayStart(from);
  const last = entries.at(-1);
  const at = last ? apiTime(last.at) : null;
  return start !== null && at !== null && at < start;
}

export interface FieldChange {
  key: string;
  before: string;
  after: string;
}

function shown(value: unknown): string {
  if (value === undefined || value === null) return "";
  return typeof value === "string" ? value : JSON.stringify(value);
}

/** The fields a row changed (or recorded), in key order: what the detail view lists. */
export function fieldChanges(entry: Pick<AuditEntryOut, "before" | "after">): FieldChange[] {
  const before = entry.before ?? {};
  const after = entry.after ?? {};
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort();
  return keys
    .map((key) => ({ key, before: shown(before[key]), after: shown(after[key]) }))
    .filter((change) => change.before !== change.after || !(change.key in before) || !(change.key in after));
}
