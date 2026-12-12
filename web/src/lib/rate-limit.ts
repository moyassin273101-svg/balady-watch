/** HTTP 429: the API's rate limit answer (`Retry-After` in seconds). */
export const RATE_LIMITED_STATUS = 429;

/** The longest wait a query repeats by itself; above it the message shows at once. */
export const MAX_AUTO_RETRY_AFTER_S = 30;

/** Shown when a 429 carries no usable `Retry-After` and no Arabic `detail`. */
export const RATE_LIMITED_MESSAGE = "عدد الطلبات كبير، حاول بعد قليل.";

/**
 * Whole seconds from a `Retry-After` header, at least 1; null when the header is absent or
 * is not a number of seconds (the API always sends seconds; an HTTP date is not expected).
 */
export function parseRetryAfter(header: string | null): number | null {
  if (header === null || !/^\s*\d{1,9}\s*$/.test(header)) return null;
  return Math.max(1, Number(header));
}

/** The 429 message for the user, with the seconds to wait. */
export function rateLimitMessage(seconds: number): string {
  return `عدد الطلبات كبير، حاول بعد ${seconds} ثانية`;
}

/** True when a query may wait `retryAfter` seconds and repeat by itself. */
export function isShortRetryAfter(retryAfter: number | null): retryAfter is number {
  return retryAfter !== null && retryAfter <= MAX_AUTO_RETRY_AFTER_S;
}
