import { describe, expect, it } from "vitest";

import { NAV_ITEMS } from "@/components/layout/nav";

import { canOpenPage, pagePermission } from "./page-permissions";

describe("pagePermission", () => {
  it("guards every page of the sidebar", () => {
    for (const item of NAV_ITEMS) {
      expect(pagePermission(item.href), item.href).not.toBeNull();
    }
  });

  it("takes the longest matching route", () => {
    expect(pagePermission("/admin")).toBe("users:manage");
    expect(pagePermission("/admin/robots")).toBe("robots:manage");
    expect(pagePermission("/cases/12")).toBe("cases:read");
    expect(pagePermission("/tasks")).toBe("tasks:read");
    expect(pagePermission("/branches/import")).toBe("imports:create");
    expect(pagePermission("/branches/12")).toBe("branches:read");
  });

  it("leaves the email-link page and unknown pages to every signed-in user", () => {
    expect(pagePermission("/tasks/open")).toBeNull();
    expect(pagePermission("/no-such-page")).toBeNull();
    expect(pagePermission("/robotics")).toBeNull();
  });
});

describe("canOpenPage", () => {
  const officer = ["assets:read", "branches:read", "cases:read", "tasks:read"];

  it("refuses a typed URL the user has no permission for", () => {
    expect(canOpenPage(officer, "/robots")).toBe(false);
    expect(canOpenPage(officer, "/admin")).toBe(false);
    expect(canOpenPage(officer, "/audit")).toBe(false);
    expect(canOpenPage(officer, "/admin/robots")).toBe(false);
    expect(canOpenPage(officer, "/branches/import")).toBe(false);
  });

  it("allows what the permissions cover, wildcards included", () => {
    expect(canOpenPage(officer, "/cases/3")).toBe(true);
    expect(canOpenPage(officer, "/tasks/open")).toBe(true);
    expect(canOpenPage(["*:*"], "/audit")).toBe(true);
    expect(canOpenPage(["robots:*"], "/robots")).toBe(true);
  });

  it("refuses everything guarded to a user without permissions", () => {
    expect(canOpenPage([], "/dashboard")).toBe(false);
    expect(canOpenPage(null, "/cases")).toBe(false);
    expect(canOpenPage([], "/tasks/open")).toBe(true);
  });
});
