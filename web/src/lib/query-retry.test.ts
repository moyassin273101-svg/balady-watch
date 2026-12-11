import { describe, expect, it } from "vitest";

import { ApiError } from "./api";
import { isNotFoundError, isRetryableError, MAX_QUERY_RETRIES, shouldRetryQuery } from "./query-retry";

describe("query retry policy", () => {
  it("never retries a 404 or 403: the out-of-scope case shows «غير موجودة» at once", () => {
    expect(shouldRetryQuery(0, new ApiError(404, "هذه الحالة غير موجودة"))).toBe(false);
    expect(shouldRetryQuery(0, new ApiError(403, "x"))).toBe(false);
    expect(shouldRetryQuery(0, { statusCode: 404, message: "x" })).toBe(false);
  });

  it("never retries other 4xx answers", () => {
    for (const status of [400, 401, 409, 422]) {
      expect(isRetryableError(new ApiError(status, "x"))).toBe(false);
    }
  });

  it("retries a network failure (status 0) and 5xx, at most MAX_QUERY_RETRIES times", () => {
    for (const error of [new ApiError(0, "x"), new ApiError(500, "x"), new ApiError(503, "x"), { statusCode: 502 }]) {
      expect(shouldRetryQuery(0, error)).toBe(true);
      expect(shouldRetryQuery(MAX_QUERY_RETRIES - 1, error)).toBe(true);
      expect(shouldRetryQuery(MAX_QUERY_RETRIES, error)).toBe(false);
    }
  });

  it("does not retry errors without a status (programming errors)", () => {
    expect(shouldRetryQuery(0, new Error("Unknown resource: x"))).toBe(false);
    expect(shouldRetryQuery(0, { statusCode: "500" })).toBe(false);
    expect(shouldRetryQuery(0, null)).toBe(false);
  });

  it("treats 403 and 404 as not found, nothing else", () => {
    expect(isNotFoundError(new ApiError(404, "x"))).toBe(true);
    expect(isNotFoundError({ statusCode: 403 })).toBe(true);
    expect(isNotFoundError(new ApiError(500, "x"))).toBe(false);
    expect(isNotFoundError(new ApiError(0, "x"))).toBe(false);
    expect(isNotFoundError(undefined)).toBe(false);
  });
});
