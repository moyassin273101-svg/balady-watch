import type * as z from "zod";

/** A validation message: an i18n key of ar.json and its parameters. */
export interface FieldIssue {
  key: string;
  params?: Record<string, unknown>;
}

/** A hand-written schema names its message as an i18n key ("tasks.noteTooLong"). */
const I18N_KEY = /^[a-z][A-Za-z]*(\.[A-Za-z]+)+$/;

/**
 * The Arabic message (as an i18n key) of one Zod issue. Hand-written checks carry their own
 * key; the limits generated from openapi.json have none, so they are named by issue code.
 */
export function issueKey(issue: z.core.$ZodIssue): FieldIssue {
  if (I18N_KEY.test(issue.message)) return { key: issue.message };
  switch (issue.code) {
    case "too_big":
      return { key: issue.origin === "string" ? "validation.tooLong" : "validation.tooBig", params: { max: Number(issue.maximum) } };
    case "too_small":
      if (issue.origin === "string" && Number(issue.minimum) <= 1) return { key: "validation.required" };
      return { key: issue.origin === "string" ? "validation.tooShort" : "validation.tooSmall", params: { min: Number(issue.minimum) } };
    case "invalid_type":
      return { key: issue.input === undefined || issue.input === null ? "validation.required" : "validation.invalid" };
    case "invalid_format":
      return { key: "validation.format" };
    default:
      return { key: "validation.invalid" };
  }
}

/** The first issue of each top-level field ("_form" for an issue on the whole object). */
export function fieldIssues(error: z.ZodError): Record<string, FieldIssue> {
  const found: Record<string, FieldIssue> = {};
  for (const issue of error.issues) {
    const field = issue.path.length > 0 ? String(issue.path[0]) : "_form";
    if (!(field in found)) found[field] = issueKey(issue);
  }
  return found;
}

/** The first issue of a failed parse, or null when the value is valid. */
export function firstIssue<T>(result: z.ZodSafeParseResult<T>): FieldIssue | null {
  return result.success ? null : issueKey(result.error.issues[0]);
}
