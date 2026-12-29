import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * The tab heartbeat through the real lib/api.ts: the API's own 409 body (ErrorOut with
 * `code`, api/errors.py) must come out of `sendHeartbeat` as the reason the session acts on.
 */
vi.mock("./oidc", () => ({
  getAccessToken: vi.fn(async () => "access"),
  renewSilently: vi.fn(async () => null),
  getUserManager: () => ({ removeUser: vi.fn(async () => undefined) }),
}));

import { sendHeartbeat } from "./robot";

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();

function refusal(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Run-Id": "7" },
  });
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("window", { dispatchEvent: () => true });
  vi.stubGlobal("CustomEvent", class extends Event {});
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("POST /robot-runs/{id}/heartbeat answered by the API", () => {
  it("409 with code run_cancelled -> cancelled", async () => {
    fetchMock.mockResolvedValue(refusal(409, { detail: "التشغيل غير نشط", code: "run_cancelled" }));
    await expect(sendHeartbeat(7)).resolves.toBe("cancelled");
    expect(fetchMock.mock.calls[0][0]).toContain("/robot-runs/7/heartbeat");
  });

  it.each(["run_completed", "run_failed", "run_expired"])("409 with code %s -> stopped", async (code) => {
    fetchMock.mockResolvedValue(refusal(409, { detail: "التشغيل غير نشط", code }));
    await expect(sendHeartbeat(7)).resolves.toBe("stopped");
  });

  it("409 without a code, or with one that is not a code, and 404 -> stopped", async () => {
    fetchMock.mockResolvedValue(refusal(409, { detail: "التشغيل غير نشط" }));
    await expect(sendHeartbeat(7)).resolves.toBe("stopped");
    fetchMock.mockResolvedValue(refusal(409, { detail: "x", code: { is: "run_cancelled" } }));
    await expect(sendHeartbeat(7)).resolves.toBe("stopped");
    fetchMock.mockResolvedValue(refusal(404, { detail: "غير موجود" }));
    await expect(sendHeartbeat(7)).resolves.toBe("stopped");
  });

  it("403 carrying the code -> error: only the run's own 409 says cancelled", async () => {
    fetchMock.mockResolvedValue(refusal(403, { detail: "غير مسموح", code: "run_cancelled" }));
    await expect(sendHeartbeat(7)).resolves.toBe("error");
  });
});
