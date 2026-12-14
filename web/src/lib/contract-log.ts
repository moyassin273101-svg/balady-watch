import type * as z from "zod";

import type { UnknownEnum } from "./enum-tolerance";

/** A path part that reads like a field name of the contract (snake_case). */
const FIELD_NAME = /^[a-z][a-z0-9_]{0,39}$/;

/**
 * The path of a field for the log. A part that does not read like a snake_case field name
 * (an array index, or a map key such as an email, a code or a number) becomes a
 * placeholder. The one exception: a map key that is itself a plain lowercase word cannot be
 * told from a field name and is logged as written.
 */
function fieldPath(path: readonly PropertyKey[]): string {
  return path.map((part) => (typeof part === "number" ? "[]" : FIELD_NAME.test(String(part)) ? String(part) : "{}")).join(".");
}

/**
 * Report an API answer that does not match the contract. Only the route template, the path
 * of each wrong field and what was expected are logged: never a field's value, an id, a
 * query string or a token (for map keys see fieldPath).
 */
export function logContractMismatch(route: string, issues: readonly z.core.$ZodIssue[]): void {
  const fields = issues.slice(0, 10).map((issue) => ({
    field: fieldPath(issue.path),
    problem: issue.code,
    expected: "expected" in issue ? String(issue.expected) : undefined,
  }));
  // eslint-disable-next-line no-console -- the only log of a contract mismatch; values are never included
  console.error("[api-contract]", route, { count: issues.length, fields });
}

const reported = new Set<string>();

/**
 * Report enum values the web does not know, once per route, field and value for the page's
 * lifetime (a list repeats the same value on every row and every refetch). The value is
 * logged only when it reads like a code (snake_case); anything else is a placeholder.
 */
export function logUnknownEnums(route: string, unknown: readonly UnknownEnum[]): void {
  for (const item of unknown) {
    const field = fieldPath(item.path);
    const value = FIELD_NAME.test(item.value) ? item.value : "{}";
    const key = `${route} ${field} ${value}`;
    if (reported.has(key)) continue;
    reported.add(key);
    // eslint-disable-next-line no-console -- tells the team to regenerate the schemas; a code, never personal data
    console.warn("[api-contract] unknown enum value", route, { field, value });
  }
}
