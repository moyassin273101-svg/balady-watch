import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({
  getAccessToken: async () => "token",
  renewSilently: async () => null,
  getUserManager: () => null,
}));

import { ApiError, apiFetch } from "./api";
import { completeTask, decideTask, uploadEvidence } from "./human-tasks";
import { QUERY_RETRY_OPTIONS } from "./query-retry";
import { MAX_AUTO_RETRY_AFTER_S, parseRetryAfter, rateLimitMessage } from "./rate-limit";
import { cancelRobotRun, startRobotRun } from "./robot";

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();

function limited(retryAfter: string | null, detail = "طلبات كثيرة."): Response {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (retryAfter !== null) headers["Retry-After"] = retryAfter;
  return new Response(JSON.stringify({ detail }), { status: 429, headers });
}

const ok = (body: unknown): Response => new Response(JSON.stringify(body), { status: 200 });

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("parseRetryAfter", () => {
  it.each([
    ["12", 12],
    [" 30 ", 30],
    ["0", 1],
    [null, null],
    ["", null],
    ["-5", null],
    ["1.5", null],
    ["Wed, 21 Oct 2026 07:28:00 GMT", null],
  ])("%s -> %s", (header, expected) => {
    expect(parseRetryAfter(header)).toBe(expected);
  });
});

describe("apiFetch on 429", () => {
  it("carries Retry-After and the message with the seconds, without repeating the call", async () => {
    fetchMock.mockResolvedValueOnce(limited("12"));
    const error = await apiFetch("/cases").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, retryAfter: 12, message: "عدد الطلبات كبير، حاول بعد 12 ثانية" });
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("falls back to the API detail when Retry-After is missing", async () => {
    fetchMock.mockResolvedValueOnce(limited(null));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ status: 429, retryAfter: null, message: "طلبات كثيرة." });
  });
});

describe("a rate-limited GET query", () => {
  const client = (): QueryClient => new QueryClient({ defaultOptions: { queries: QUERY_RETRY_OPTIONS } });
  const getCases = () => apiFetch<number[]>("/cases").then((r) => r.data);

  it("repeats once after Retry-After and succeeds", async () => {
    fetchMock.mockResolvedValueOnce(limited("5")).mockResolvedValueOnce(ok([1]));
    const result = client().fetchQuery({ queryKey: ["cases"], queryFn: getCases });

    await vi.advanceTimersByTimeAsync(4900);
    expect(fetchMock).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(200);
    await expect(result).resolves.toEqual([1]);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("repeats only once: a second 429 shows its message", async () => {
    fetchMock.mockResolvedValueOnce(limited("2")).mockResolvedValueOnce(limited("3")).mockResolvedValue(ok([1]));
    const result = client().fetchQuery({ queryKey: ["cases"], queryFn: getCases }).catch((e: unknown) => e);

    await vi.advanceTimersByTimeAsync(60_000);
    expect(await result).toMatchObject({ status: 429, message: rateLimitMessage(3) });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("shows the message at once when Retry-After is above the cap", async () => {
    fetchMock.mockResolvedValue(limited(String(MAX_AUTO_RETRY_AFTER_S + 1)));
    const result = client().fetchQuery({ queryKey: ["cases"], queryFn: getCases }).catch((e: unknown) => e);

    await vi.advanceTimersByTimeAsync(0);
    expect(await result).toMatchObject({ status: 429, message: rateLimitMessage(MAX_AUTO_RETRY_AFTER_S + 1) });
    await vi.advanceTimersByTimeAsync(120_000);
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe("a rate-limited write", () => {
  const file = new File(["%PDF-1.4"], "proof.pdf", { type: "application/pdf" });

  it.each([
    ["complete", () => completeTask(4, "تم", null)],
    ["decide (approve)", () => decideTask(4, "approve", "")],
    ["upload", () => uploadEvidence(9, file)],
    ["robot run", () => startRobotRun(4)],
    ["robot cancel", () => cancelRobotRun(6)],
  ])("%s is sent once and shows the message, even with a short Retry-After", async (_name, call) => {
    fetchMock.mockResolvedValue(limited("2"));
    const result = call().catch((e: unknown) => e);

    await vi.advanceTimersByTimeAsync(120_000);
    expect(await result).toMatchObject({ status: 429, message: "عدد الطلبات كبير، حاول بعد 2 ثانية" });
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
  });
});
