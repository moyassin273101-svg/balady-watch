/**
 * The only place that turns API date strings into Date objects (eslint and
 * datetime-guard.test.ts refuse `new Date(value)` elsewhere).
 *
 * - datetime fields are UTC instants. Before the backend sends an offset they arrive
 *   without one ("2026-12-05T23:54:28.657"); that text is read as UTC, never as the
 *   device's local time. With "Z" or "+03:00" the text is read as it is.
 * - date fields ("2026-12-13") are calendar dates with no time zone; they are read and
 *   shown as the same day on every device.
 * - Times are shown in Riyadh time, whatever the device's time zone.
 */

/** Gregorian calendar with Latin digits, so branch codes and dates read consistently. */
const LOCALE = "ar-SA-u-ca-gregory-nu-latn";
const RIYADH = "Asia/Riyadh";
const NO_VALUE = "—";

const DATE_TIME = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?::(\d{2})(?:\.(\d+))?)?(?:(Z)|([+-]\d{2}):?(\d{2}))?$/i;
const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

const dateFmt = new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", year: "numeric", month: "short", day: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat(LOCALE, {
  timeZone: RIYADH,
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** An API datetime as an instant; text without an offset is UTC. Null when missing or invalid. */
export function parseApiDateTime(value: string | null | undefined): Date | null {
  const text = value?.trim();
  const match = text ? DATE_TIME.exec(text) : null;
  if (!text || !match) return null;
  // ECMAScript guarantees only ".sss" (3 digits), "Z" and "+HH:MM": the API sends 6 fraction
  // digits, so cut them to 3 (no rounding), and normalize "z" and "+HHMM".
  const [, upToMinutes, seconds = "00", fraction = "", , offsetHours, offsetMinutes] = match;
  const millis = fraction.slice(0, 3).padEnd(3, "0");
  const offset = offsetHours ? `${offsetHours}:${offsetMinutes}` : "Z";
  const date = new Date(`${upToMinutes}:${seconds}.${millis}${offset}`);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** An API date ("YYYY-MM-DD") as UTC midnight of that day, no time zone shift. Null when invalid. */
export function parseApiDate(value: string | null | undefined): Date | null {
  const match = value ? DATE_ONLY.exec(value.trim()) : null;
  if (!match) return null;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCMonth() === month - 1 && date.getUTCDate() === day ? date : null;
}

/** Milliseconds since the epoch of an API datetime, or null. */
export function apiTime(value: string | null | undefined): number | null {
  return parseApiDateTime(value)?.getTime() ?? null;
}

/** "13 ديسمبر 2026" for an API date; "—" when invalid. */
export function formatDate(value: string): string {
  const date = parseApiDate(value);
  return date ? dateFmt.format(date) : NO_VALUE;
}

/** Day, month and time in Riyadh for an API datetime; "—" when invalid. */
export function formatDateTime(value: string): string {
  const date = parseApiDateTime(value);
  return date ? dateTimeFmt.format(date) : NO_VALUE;
}

/*
 * Calendar days ("YYYY-MM-DD", the API's date format) for the expiry calendar. The arithmetic
 * runs on UTC midnights, so no device time zone or daylight saving shifts a day.
 */
const DAY_MS = 24 * 60 * 60 * 1000;
const monthFmt = new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", year: "numeric", month: "long" });
const dayLongFmt = new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", weekday: "long", year: "numeric", month: "long", day: "numeric" });
const riyadhDayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: RIYADH, year: "numeric", month: "2-digit", day: "2-digit" });

function dayKey(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** Today in Riyadh as "YYYY-MM-DD" (the day the API's `days_left` counts from). */
export function riyadhToday(now: Date): string {
  const parts = Object.fromEntries(riyadhDayFmt.formatToParts(now).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}

/** "YYYY-MM-DD" of a day of a month (month 1-12); null when the day does not exist. */
export function calendarDay(year: number, month: number, day: number): string | null {
  const date = new Date(Date.UTC(year, month - 1, day));
  const valid = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return valid && year >= 1 ? dayKey(date) : null;
}

/** Days in a month (month 1-12), leap years included. */
export function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

/** Column of a day in a week that starts on Saturday: 0 Saturday ... 6 Friday; -1 when invalid. */
export function weekColumn(value: string): number {
  const date = parseApiDate(value);
  return date ? (date.getUTCDay() + 1) % 7 : -1;
}

/** A day plus `days` (negative goes back); null when the day is invalid. */
export function addDays(value: string, days: number): string | null {
  const date = parseApiDate(value);
  return date ? dayKey(new Date(date.getTime() + days * DAY_MS)) : null;
}

/** Whole days from `from` to `to` (negative when `to` is earlier); null when either is invalid. */
export function daysBetween(from: string, to: string): number | null {
  const [a, b] = [parseApiDate(from), parseApiDate(to)];
  return a && b ? Math.round((b.getTime() - a.getTime()) / DAY_MS) : null;
}

/** "ديسمبر 2026" for a month (1-12). */
export function formatMonth(year: number, month: number): string {
  return monthFmt.format(new Date(Date.UTC(year, month - 1, 1)));
}

/** "الثلاثاء، 22 ديسمبر 2026" for an API date; "—" when invalid. */
export function formatDayLong(value: string): string {
  const date = parseApiDate(value);
  return date ? dayLongFmt.format(date) : NO_VALUE;
}

const riyadhClockFmt = new Intl.DateTimeFormat("en-GB", { timeZone: RIYADH, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/** The time in Riyadh as "HH:MM" (24 hours), for a time field's default. */
export function riyadhClock(now: Date): string {
  const parts = Object.fromEntries(riyadhClockFmt.formatToParts(now).map((p) => [p.type, p.value]));
  return `${parts.hour}:${parts.minute}`;
}

const riyadhTimeFmt = new Intl.DateTimeFormat("en-GB", {
  timeZone: RIYADH,
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

/** The time in Riyadh as "HH:MM:SS" (24 hours), for a moment the screen itself recorded. */
export function riyadhTime(at: Date): string {
  const parts = Object.fromEntries(riyadhTimeFmt.formatToParts(at).map((p) => [p.type, p.value]));
  return `${parts.hour}:${parts.minute}:${parts.second}`;
}

/** Riyadh has no daylight saving: always UTC+03:00. */
export const RIYADH_OFFSET = "+03:00";

/**
 * A day ("YYYY-MM-DD") and a time ("HH:MM") read on a Riyadh clock, as an ISO 8601 instant
 * with its offset ("2026-12-21T09:30:00+03:00"); null when either is not a real day or time.
 */
export function riyadhInstant(day: string, time: string): string | null {
  const d = DATE_ONLY.exec(day);
  const clock = /^(\d{2}):(\d{2})$/.exec(time);
  if (!d || !clock || Number(clock[1]) > 23 || Number(clock[2]) > 59) return null;
  if (calendarDay(Number(d[1]), Number(d[2]), Number(d[3])) === null) return null;
  return `${day}T${time}:00${RIYADH_OFFSET}`;
}
