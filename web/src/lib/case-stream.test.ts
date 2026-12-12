import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const oidc = vi.hoisted(() => ({
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  renewSilently: vi.fn<() => Promise<string | null>>(),
}));
vi.mock("./oidc", () => ({ ...oidc, getUserManager: () => null }));
vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return { ...actual, API_BASE: "https://api.test/api/v1" };
});

import { isFinalCaseEvent, openCaseStream, type StreamStatus } from "./case-stream";
import type { SseEvent } from "./sse";

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();

function sse(...chunks: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

const closedCase = 'id: 9\nevent: case\ndata: {"id":1,"state":"closed"}\n\n';

function open(): { events: SseEvent[]; statuses: string[]; close: () => void } {
  const events: SseEvent[] = [];
  const statuses: string[] = [];
  const close = openCaseStream(1, {
    onEvent: (event) => events.push(event),
    onStatus: (status: StreamStatus, message?: string) => statuses.push(message ? `${status}:${message}` : status),
    backoffMs: () => 0,
  });
  return { events, statuses, close };
}

const header = (call: number, name: string): string | null =>
  new Headers(fetchMock.mock.calls[call][1].headers).get(name);

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  oidc.getAccessToken.mockResolvedValue("tok-1");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("openCaseStream", () => {
  it("sends the token in the Authorization header, never in the URL", async () => {
    fetchMock.mockResolvedValueOnce(sse(closedCase));
    const { statuses } = open();
    await vi.waitFor(() => expect(statuses).toContain("ended"));

    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe("https://api.test/api/v1/cases/1/events/stream");
    expect(url).not.toContain("tok-1");
    expect(header(0, "Authorization")).toBe("Bearer tok-1");
    expect(header(0, "Accept")).toBe("text/event-stream");
    expect(header(0, "Last-Event-ID")).toBeNull();
  });

  it("delivers events and stops for good on the final case event", async () => {
    fetchMock.mockResolvedValueOnce(sse('id: 3\nevent: agent_step\ndata: {"id":5}\n\n', closedCase));
    const { events, statuses } = open();
    await vi.waitFor(() => expect(statuses).toEqual(["connecting", "live", "ended"]));
    expect(events.map((e) => e.event)).toEqual(["agent_step", "case"]);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("reconnects with Last-Event-ID and a fresh token after the stream closes", async () => {
    oidc.getAccessToken.mockResolvedValueOnce("tok-1").mockResolvedValueOnce("tok-2");
    fetchMock.mockResolvedValueOnce(sse(": ping\n\n", "id: 41\nevent: task\ndata: {}\n\n")).mockResolvedValueOnce(sse(closedCase));
    const { statuses } = open();
    await vi.waitFor(() => expect(statuses.at(-1)).toBe("ended"));

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(header(1, "Last-Event-ID")).toBe("41");
    expect(header(1, "Authorization")).toBe("Bearer tok-2");
    expect(statuses).toEqual(["connecting", "live", "reconnecting", "live", "ended"]);
  });

});

describe("openCaseStream failures", () => {
  it("retries after a network error", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed")).mockResolvedValueOnce(sse(closedCase));
    const { statuses } = open();
    await vi.waitFor(() => expect(statuses.at(-1)).toBe("ended"));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("renews silently once on 401, then fails on a second 401", async () => {
    oidc.renewSilently.mockResolvedValue("tok-new");
    fetchMock.mockResolvedValue(new Response(null, { status: 401 }));
    const { statuses } = open();
    await vi.waitFor(() => expect(statuses.at(-1)).toMatch(/^failed:/));
    expect(oidc.renewSilently).toHaveBeenCalledOnce();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("fails without retrying on 404, with the API's Arabic detail", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: "الحالة غير موجودة" }), { status: 404 }));
    const { statuses } = open();
    await vi.waitFor(() => expect(statuses.at(-1)).toBe("failed:الحالة غير موجودة"));
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("stops reconnecting once closed by the caller", async () => {
    // A fresh Response per call: a body can be read only once.
    fetchMock.mockImplementation(async () => sse(": ping\n\n"));
    const { statuses, close } = open();
    await vi.waitFor(() => expect(statuses).toContain("live"));
    close();
    const calls = fetchMock.mock.calls.length;
    const seen = statuses.length;
    await new Promise((r) => setTimeout(r, 30));
    expect(fetchMock.mock.calls.length).toBe(calls);
    expect(statuses.length).toBe(seen);
  });

  it("starts no fetch after close() during the reconnect wait", async () => {
    fetchMock.mockRejectedValue(new TypeError("fetch failed"));
    const statuses: string[] = [];
    const close = openCaseStream(1, {
      onEvent: () => undefined,
      onStatus: (status) => statuses.push(status),
      backoffMs: () => 200,
    });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
    close();
    await new Promise((r) => setTimeout(r, 300));
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(statuses).toEqual(["connecting"]);
  });

  it("starts no fetch when closed while the token is still loading", async () => {
    let giveToken: (token: string) => void = () => undefined;
    oidc.getAccessToken.mockReturnValue(new Promise((resolve) => (giveToken = resolve)));
    const { statuses, close } = open();
    close();
    giveToken("tok-1");
    await new Promise((r) => setTimeout(r, 20));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(statuses).toEqual(["connecting"]);
  });

  it("cancels an open stream on close() and delivers no more events", async () => {
    let push: (chunk: string) => void = () => undefined;
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        push = (chunk) => controller.enqueue(new TextEncoder().encode(chunk));
      },
      cancel() {
        cancelled = true;
      },
    });
    fetchMock.mockResolvedValueOnce(new Response(body, { status: 200 }));
    const { events, statuses, close } = open();
    await vi.waitFor(() => expect(statuses).toContain("live"));
    close();
    await vi.waitFor(() => expect(cancelled).toBe(true));
    try {
      push("id: 1\nevent: task\ndata: {}\n\n");
    } catch {
      // The cancelled stream may refuse the chunk; either way nothing is delivered.
    }
    await new Promise((r) => setTimeout(r, 20));
    expect(events).toEqual([]);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(statuses).toEqual(["connecting", "live"]);
  });
});

describe("isFinalCaseEvent", () => {
  it.each([
    ["case", '{"state":"closed"}', true],
    ["case", '{"state":"cancelled"}', true],
    ["case", '{"state":"in_progress"}', false],
    ["task", '{"state":"closed"}', false],
    ["case", "not json", false],
  ])("%s %s -> %s", (event, data, expected) => {
    expect(isFinalCaseEvent({ id: "1", event, data })).toBe(expected);
  });
});
