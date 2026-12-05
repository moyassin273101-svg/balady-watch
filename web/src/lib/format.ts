/** Gregorian calendar with Latin digits, so branch codes and dates read consistently. */
const LOCALE = "ar-SA-u-ca-gregory-nu-latn";

const dateFmt = new Intl.DateTimeFormat(LOCALE, { year: "numeric", month: "short", day: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat(LOCALE, {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** Parse "YYYY-MM-DD" as a local date; `new Date("YYYY-MM-DD")` would read it as UTC. */
export function parseLocalDate(value: string): Date {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : new Date(value);
}

export function formatDate(value: string): string {
  return dateFmt.format(parseLocalDate(value));
}

export function formatDateTime(iso: string): string {
  return dateTimeFmt.format(new Date(iso));
}
