import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch } from "./api";
import { linkErrorKey, openTaskLink, resolveTaskLink, taskHref } from "./task-links";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return { ...actual, apiFetch: vi.fn() };
});
const fetchMock = vi.mocked(apiFetch);

// A block body: a function returned from beforeEach runs as teardown (mockReset returns the mock).
beforeEach(() => {
  fetchMock.mockReset();
});

/** The API refusing the request with this status. */
function refuse(status: number, message = "x"): () => Promise<never> {
  return () => Promise.reject(new ApiError(status, message));
}

describe("openTaskLink", () => {
  it("a token longer than the API accepts gets its own message and is never sent", async () => {
    expect(await openTaskLink("t".repeat(201))).toEqual({ errorKey: "taskLink.invalid", detail: null });
    expect(await openTaskLink("t".repeat(200))).not.toHaveProperty("errorKey", "taskLink.invalid");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("a valid token leads to the task on its case page", async () => {
    fetchMock.mockResolvedValue({ data: { task_id: 5, case_id: 2 }, total: null });
    expect(await openTaskLink("valid-1")).toEqual({ href: "/cases/2#task-5" });
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/task-links/resolve");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ token: "valid-1" });
  });

  it.each([
    [403, "taskLink.forbidden"],
    [404, "taskLink.notFound"],
    [410, "taskLink.expired"],
    [500, "taskLink.failed"],
  ])("HTTP %s shows %s", async (status, key) => {
    fetchMock.mockImplementation(refuse(status, "تفاصيل من الخادم"));
    expect(await openTaskLink(`refused-${status}`)).toEqual({ errorKey: key, detail: null });
  });

  it("keeps the detail when the server was not reached", async () => {
    fetchMock.mockImplementation(refuse(0, "تعذّر الاتصال بالخادم."));
    expect(await openTaskLink("down-1")).toEqual({ errorKey: "taskLink.failed", detail: "تعذّر الاتصال بالخادم." });
  });

  it("a link without a token is refused without a request", async () => {
    expect(await openTaskLink("")).toEqual({ errorKey: "taskLink.missing", detail: null });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("resolveTaskLink", () => {
  it("sends one HTTP request per token, even when called twice (StrictMode)", async () => {
    fetchMock.mockResolvedValue({ data: { task_id: 9, case_id: 4 }, total: null });
    const first = resolveTaskLink("once-1");
    const second = resolveTaskLink("once-1");
    expect(await second).toEqual(await first);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    // A later call (the effect's re-run) still reuses the first result.
    expect(await resolveTaskLink("once-1")).toEqual({ task_id: 9, case_id: 4 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("a second open of a refused token shows the first error, not a fresh 410", async () => {
    fetchMock.mockImplementationOnce(refuse(403)).mockImplementationOnce(refuse(410));
    expect(await openTaskLink("other-user-1")).toEqual({ errorKey: "taskLink.forbidden", detail: null });
    expect(await openTaskLink("other-user-1")).toEqual({ errorKey: "taskLink.forbidden", detail: null });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("helpers", () => {
  it("maps statuses and builds the task URL", () => {
    expect(linkErrorKey(410)).toBe("taskLink.expired");
    expect(taskHref({ task_id: 1, case_id: 3 })).toBe("/cases/3#task-1");
  });
});
