import { describe, expect, it } from "vitest";

import { isAuthRoute, returnPath, safeReturnTo } from "./oidc-routes";

describe("sign-in round-trip", () => {
  it("a signed-out user on an email link comes back to the same link", () => {
    const back = returnPath({ pathname: "/tasks/open", search: "?token=abc&action=complete" });
    expect(back).toBe("/tasks/open?token=abc&action=complete");
    expect(safeReturnTo(back)).toBe(back);
  });

  it("falls back to the dashboard for anything that is not a same-origin path", () => {
    expect(safeReturnTo(undefined)).toBe("/dashboard");
    expect(safeReturnTo("https://evil.test/x")).toBe("/dashboard");
    expect(safeReturnTo("//evil.test/x")).toBe("/dashboard");
    expect(safeReturnTo("/auth/callback?code=1")).toBe("/dashboard");
    expect(safeReturnTo("/auth?x=1")).toBe("/dashboard");
    expect(safeReturnTo("/cases/3")).toBe("/cases/3");
  });

  it("recognises the OIDC routes", () => {
    expect(isAuthRoute("/auth/silent-callback")).toBe(true);
    expect(isAuthRoute("/authors")).toBe(false);
  });
});
