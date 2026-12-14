import type * as z from "zod";

/** A path part that reads like a field name of the contract (snake_case). */
const FIELD_NAME = /^[a-z][a-z0-9_]{0,39}$/;

/**
 * Report an API answer that does not match the contract. Only the route template, the path
 * of each wrong field and what was expected are logged: never a value, an id, a query
 * string or a token. A path part that does not read like a snake_case field name (an array
 * index, or a map key such as an email, a code or a number) is logged as a placeholder; a
 * map key that is itself a plain lowercase word is indistinguishable from a field name.
 */
export function logContractMismatch(route: string, issues: readonly z.core.$ZodIssue[]): void {
  const fields = issues.slice(0, 10).map((issue) => ({
    field: issue.path.map((part) => (typeof part === "number" ? "[]" : FIELD_NAME.test(String(part)) ? String(part) : "{}")).join("."),
    problem: issue.code,
    expected: "expected" in issue ? String(issue.expected) : undefined,
  }));
  // eslint-disable-next-line no-console -- the only log of a contract mismatch; values are never included
  console.error("[api-contract]", route, { count: issues.length, fields });
}
