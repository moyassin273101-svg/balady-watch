import { describe, expect, it, vi } from "vitest";

import { singleFlight } from "./single-flight";

describe("singleFlight", () => {
  it("shares one call between concurrent callers", async () => {
    let resolve: (value: string) => void = () => {};
    const fn = vi.fn(() => new Promise<string>((r) => (resolve = r)));
    const once = singleFlight(fn);

    const calls = [once(), once(), once()];
    resolve("token");

    await expect(Promise.all(calls)).resolves.toEqual(["token", "token", "token"]);
    expect(fn).toHaveBeenCalledOnce();
  });

  it("starts a new call after the previous one settled", async () => {
    const fn = vi.fn().mockResolvedValueOnce("a").mockResolvedValueOnce("b");
    const once = singleFlight<string>(fn);

    await expect(once()).resolves.toBe("a");
    await expect(once()).resolves.toBe("b");
    expect(fn).toHaveBeenCalledTimes(2);
  });

  it("shares a rejection and recovers on the next call", async () => {
    const fn = vi.fn().mockRejectedValueOnce(new Error("login_required")).mockResolvedValueOnce("ok");
    const once = singleFlight<string>(fn);

    const [first, second] = await Promise.allSettled([once(), once()]);
    expect(first.status).toBe("rejected");
    expect(second.status).toBe("rejected");
    expect(fn).toHaveBeenCalledOnce();
    await expect(once()).resolves.toBe("ok");
  });
});
