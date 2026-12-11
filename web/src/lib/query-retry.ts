import { ApiError } from "./api";

/** Retries after the first failure, for the failures worth retrying. */
export const MAX_QUERY_RETRIES = 3;

/**
 * True when a failed request may succeed if repeated: the server was not reached (status 0)
 * or answered 5xx. A 4xx answer is final: a case outside the user's scope (404/403) must show
 * «هذه الحالة غير موجودة» at once, not after ~10 s of retries.
 */
export function isRetryableError(error: unknown): boolean {
  const status = statusOf(error);
  return status !== null && (status === 0 || status >= 500);
}

/** TanStack Query's `retry` for every Refine query (see RefineProvider). */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  return failureCount < MAX_QUERY_RETRIES && isRetryableError(error);
}

/** 403 or 404: the item does not exist for this user (the API answers 404 outside the scope). */
export function isNotFoundError(error: unknown): boolean {
  const status = statusOf(error);
  return status === 403 || status === 404;
}

/** ApiError.status, or Refine's HttpError.statusCode; null for any other error. */
function statusOf(error: unknown): number | null {
  if (error instanceof ApiError) return error.status;
  if (typeof error === "object" && error !== null && "statusCode" in error) {
    const code = (error as { statusCode: unknown }).statusCode;
    return typeof code === "number" ? code : null;
  }
  return null;
}
