import type * as z from "zod";

/** An enum value of an answer that the web's schemas do not list (yet). */
export interface UnknownEnum {
  path: PropertyKey[];
  value: string;
}

export type Tolerant<T> =
  | { success: true; data: T; unknown: UnknownEnum[] }
  | { success: false; issues: readonly z.core.$ZodIssue[] };

/** Longest unknown value that is kept: a code such as "suspended", not free text. */
const MAX_VALUE_LENGTH = 64;

function valueAt(root: unknown, path: readonly PropertyKey[]): unknown {
  let node = root;
  for (const part of path) {
    if (typeof node !== "object" || node === null) return undefined;
    node = (node as Record<PropertyKey, unknown>)[part];
  }
  return node;
}

/** Write `value` where `path` already leads; false when the place does not exist. */
function setAt(root: unknown, path: readonly PropertyKey[], value: string): boolean {
  const parent = valueAt(root, path.slice(0, -1));
  const key = path[path.length - 1];
  if (typeof parent !== "object" || parent === null || key === undefined || !(key in parent)) return false;
  (parent as Record<PropertyKey, unknown>)[key] = value;
  return true;
}

/**
 * The issue as "a text value outside a list of text values", with a listed value to stand
 * in for it; null for every other problem (missing field, wrong type, empty or long text).
 * A list of one is a literal (an event name, a fixed mode), not an enum: it stays strict.
 */
function unknownEnum(issue: z.core.$ZodIssue, input: unknown): (UnknownEnum & { standIn: string }) | null {
  if (issue.code !== "invalid_value" || issue.path.length === 0) return null;
  const listed = issue.values.filter((item): item is string => typeof item === "string" && item !== "");
  if (listed.length < 2 || listed.length !== issue.values.length) return null;
  const value = valueAt(input, issue.path);
  if (typeof value !== "string" || value === "" || value.length > MAX_VALUE_LENGTH) return null;
  return { path: [...issue.path], value, standIn: listed[0] };
}

/**
 * Parse an API answer, strict on everything except enum values: a text value the schema
 * does not list is kept as the API sent it (the screens show it with a neutral label), so
 * a new state on the server does not turn a whole page into an error. A missing field, a
 * wrong type, a null where none is allowed and every other mismatch still fail.
 *
 * How: each unknown value is swapped for a listed one, the answer is parsed again in full,
 * then the API's own value is put back in the parsed result.
 */
export function parseTolerant<T>(schema: z.ZodType<T>, input: unknown): Tolerant<T> {
  const strict = schema.safeParse(input);
  if (strict.success) return { success: true, data: strict.data, unknown: [] };

  const unknown: (UnknownEnum & { standIn: string })[] = [];
  for (const issue of strict.error.issues) {
    const found = unknownEnum(issue, input);
    if (!found) return { success: false, issues: strict.error.issues };
    unknown.push(found);
  }
  const patched: unknown = structuredClone(input);
  for (const item of unknown) setAt(patched, item.path, item.standIn);
  const again = schema.safeParse(patched);
  if (!again.success) return { success: false, issues: again.error.issues };
  // Never return the stand-in: if the value cannot be put back, the answer is refused.
  for (const item of unknown) {
    if (!setAt(again.data, item.path, item.value)) return { success: false, issues: strict.error.issues };
  }
  return { success: true, data: again.data, unknown: unknown.map(({ path, value }) => ({ path, value })) };
}
