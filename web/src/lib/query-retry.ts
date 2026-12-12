import { ApiError } from "./api";
import { isShortRetryAfter, RATE_LIMITED_STATUS } from "./rate-limit";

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

/** Repeats of a rate-limited (429) query: one, after its `Retry-After`. */
export const MAX_RATE_LIMIT_RETRIES = 1;

/**
 * TanStack Query's `retry` for every Refine query (see RefineProvider). Queries are GETs.
 * A 429 repeats once, and only when its `Retry-After` is short (at most
 * MAX_AUTO_RETRY_AFTER_S); a longer or unknown wait shows the message at once.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (statusOf(error) === RATE_LIMITED_STATUS) {
    return failureCount < MAX_RATE_LIMIT_RETRIES && isShortRetryAfter(retryAfterOf(error));
  }
  return failureCount < MAX_QUERY_RETRIES && isRetryableError(error);
}

/**
 * TanStack Query's `retryDelay` (ms): a 429 waits its `Retry-After`; other failures keep
 * TanStack's default back-off (1 s, 2 s, 4 s ... at most 30 s).
 */
export function queryRetryDelay(failureCount: number, error: unknown): number {
  const retryAfter = retryAfterOf(error);
  if (statusOf(error) === RATE_LIMITED_STATUS && isShortRetryAfter(retryAfter)) return retryAfter * 1000;
  return Math.min(1000 * 2 ** failureCount, 30_000);
}

/** The `queries` defaults of the app's QueryClient (RefineProvider). */
export const QUERY_RETRY_OPTIONS = { retry: shouldRetryQuery, retryDelay: queryRetryDelay };

/** ApiError.retryAfter (seconds); null for any other error. */
function retryAfterOf(error: unknown): number | null {
  return error instanceof ApiError ? error.retryAfter : null;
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
