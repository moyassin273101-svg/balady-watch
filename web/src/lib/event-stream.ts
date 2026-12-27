"use client";

import { API_BASE, errorMessage, SERVER_DOWN_MESSAGE } from "./api";
import { getAccessToken, renewSilently } from "./oidc";
import { SseParser, type SseEvent } from "./sse";

/**
 * Fetch-based SSE client for the API's event streams. EventSource cannot send headers, and
 * tokens never go in the URL, so the bearer token is sent in the Authorization header. On a
 * dropped or expired stream it reconnects with a fresh token and Last-Event-ID; it stops
 * for good after an event `isFinal` accepts (lib/case-stream.ts: a closed case).
 */
export type StreamStatus = "connecting" | "live" | "reconnecting" | "ended" | "failed";

export interface EventStreamOptions {
  onEvent: (event: SseEvent) => void;
  onStatus: (status: StreamStatus, message?: string) => void;
  /** Delay before reconnect attempt n (1-based); exponential up to 30 s by default. */
  backoffMs?: (attempt: number) => number;
  /** The event after which the stream is over for good (no reconnect); none by default. */
  isFinal?: (event: SseEvent) => boolean;
}

type Outcome = "ended" | "closed" | "retry" | "unauthorized" | { fatal: string };

const MAX_BACKOFF_MS = 30_000;

export function defaultBackoff(attempt: number): number {
  return Math.min(1000 * 2 ** (attempt - 1), MAX_BACKOFF_MS);
}

/**
 * Open the stream; returns a function that closes it. After close() nothing more happens:
 * the pending request and reader are cancelled, no reconnect timer fires, no fetch is
 * started and no callback is called.
 */
export function openEventStream(path: string, options: EventStreamOptions): () => void {
  const controller = new AbortController();
  const { signal } = controller;
  runStream(path, options, signal).catch(() => {
    if (!signal.aborted) options.onStatus("failed", SERVER_DOWN_MESSAGE);
  });
  return () => controller.abort();
}

async function runStream(path: string, options: EventStreamOptions, signal: AbortSignal): Promise<void> {
  const backoff = options.backoffMs ?? defaultBackoff;
  const cursor = { lastId: null as string | null, opened: false };
  let attempt = 0;
  let renewed = false;
  while (!signal.aborted) {
    options.onStatus(attempt === 0 && !cursor.opened ? "connecting" : "reconnecting");
    cursor.opened = false;
    const outcome = await connectOnce(path, cursor, options, signal);
    if (signal.aborted) return;
    if (outcome === "ended") return options.onStatus("ended");
    if (typeof outcome === "object") return options.onStatus("failed", outcome.fatal);
    if (outcome === "unauthorized") {
      // One silent renew per failure streak; a second 401 means the session is gone.
      const token = renewed ? null : await renewSilently();
      if (signal.aborted) return;
      if (!token) return options.onStatus("failed", errorMessage(401, null));
      renewed = true;
      continue;
    }
    if (cursor.opened) [attempt, renewed] = [0, false];
    attempt += 1;
    await sleep(backoff(attempt), signal);
  }
}

async function connectOnce(
  path: string,
  cursor: { lastId: string | null; opened: boolean },
  options: EventStreamOptions,
  signal: AbortSignal,
): Promise<Outcome> {
  const token = await getAccessToken();
  if (signal.aborted) return "closed";
  const headers = new Headers({ Accept: "text/event-stream" });
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (cursor.lastId !== null) headers.set("Last-Event-ID", cursor.lastId);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { headers, signal, cache: "no-store" });
  } catch {
    return "retry";
  }
  if (signal.aborted) return "closed";
  if (response.status === 401) return "unauthorized";
  if (response.status >= 500) return "retry";
  if (!response.ok || !response.body) {
    const body: unknown = await response.json().catch(() => null);
    return { fatal: response.ok ? SERVER_DOWN_MESSAGE : errorMessage(response.status, body) };
  }
  cursor.opened = true;
  options.onStatus("live");
  return readEvents(response.body, cursor, options, signal);
}

async function readEvents(
  body: ReadableStream<Uint8Array>,
  cursor: { lastId: string | null },
  options: EventStreamOptions,
  signal: AbortSignal,
): Promise<Outcome> {
  const decoder = new TextDecoder();
  const parser = new SseParser();
  let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  // close() cancels the read even when the body does not follow the fetch signal.
  const cancel = (): void => void reader?.cancel().catch(() => undefined);
  signal.addEventListener("abort", cancel, { once: true });
  try {
    reader = body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done || signal.aborted) return "closed";
      for (const event of parser.feed(decoder.decode(value, { stream: true }))) {
        if (signal.aborted) return "closed";
        // Last-Event-ID must be an integer >= 0 (else 422).
        if (event.id !== null && /^\d+$/.test(event.id)) cursor.lastId = event.id;
        options.onEvent(event);
        if (options.isFinal?.(event)) {
          await reader.cancel().catch(() => undefined);
          return "ended";
        }
      }
    }
  } catch {
    return "retry";
  } finally {
    signal.removeEventListener("abort", cancel);
  }
}

/** Wait before a reconnect. Always a real timer (also for 0 ms) so a tight retry loop
 * still yields to other tasks such as close(); abort clears the timer at once. */
function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted) return resolve();
    const onAbort = (): void => {
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, Math.max(0, ms));
    signal.addEventListener("abort", onAbort, { once: true });
  });
}
