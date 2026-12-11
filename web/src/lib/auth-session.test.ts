import { describe, expect, it } from "vitest";

import { watchSession, type SessionEvents, type SessionHandlers, type SessionTimers } from "./auth-session";
import { isAuthRoute, safeReturnTo } from "./oidc-routes";

function fakes() {
  const log: string[] = [];
  const pending = new Map<number, () => void>();
  let next = 1;
  const listen = (name: string) => () => {
    log.push(`+${name}`);
    return () => log.push(`-${name}`);
  };
  const events: SessionEvents = {
    addUserLoaded: listen("loaded"),
    addUserUnloaded: listen("unloaded"),
    addSilentRenewError: listen("silentError"),
  };
  const handlers: SessionHandlers = {
    load: () => log.push("load"),
    unloaded: () => log.push("unloadedCb"),
    silentRenewError: () => log.push("silentCb"),
    unauthenticated: () => log.push("unauthCb"),
  };
  const timers: SessionTimers = {
    setTimeout: (cb) => {
      pending.set(next, cb);
      return next++;
    },
    clearTimeout: (id) => void pending.delete(id),
    addEventListener: (type) => void log.push(`+${type}`),
    removeEventListener: (type) => void log.push(`-${type}`),
  };
  const flush = () => {
    for (const [id, cb] of pending) {
      pending.delete(id);
      cb();
    }
  };
  return { log, events, handlers, timers, flush };
}

describe("watchSession", () => {
  it("starts nothing on the OIDC callback", () => {
    const f = fakes();
    const stop = watchSession("/auth/callback", f.events, f.handlers, f.timers);
    f.flush();
    stop();
    expect(f.log).toEqual([]);
  });

  it("loads the user and listens on an app page, and cleans everything up", () => {
    const f = fakes();
    const stop = watchSession("/cases/9", f.events, f.handlers, f.timers);
    f.flush();
    stop();
    expect(f.log).toEqual([
      "+loaded",
      "+unloaded",
      "+silentError",
      "+auth:unauthenticated",
      "load",
      "-loaded",
      "-unloaded",
      "-silentError",
      "-auth:unauthenticated",
    ]);
  });

  it("after the callback navigates client-side, the re-run loads the user (no stall on «جارٍ التحميل…»)", () => {
    // AuthProvider keys its effect on isAuthRoute(pathname): the key must change on the way out.
    const target = safeReturnTo("/cases/9");
    expect(isAuthRoute("/auth/callback")).not.toBe(isAuthRoute(target));

    const f = fakes();
    const stopCallback = watchSession("/auth/callback", f.events, f.handlers, f.timers);
    stopCallback();
    watchSession(target, f.events, f.handlers, f.timers);
    f.flush();
    expect(f.log.filter((entry) => entry === "load")).toHaveLength(1);
  });

  it("a cleanup before the first tick cancels the pending load", () => {
    const f = fakes();
    watchSession("/dashboard", f.events, f.handlers, f.timers)();
    f.flush();
    expect(f.log).not.toContain("load");
  });
});
