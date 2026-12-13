import { describe, expect, it } from "vitest";

import { can, canPermission } from "./permissions";

describe("can", () => {
  it("grants an exact match", () => {
    expect(can(["cases:read", "tasks:complete"], "tasks", "complete")).toBe(true);
  });

  it("grants every action of a resource wildcard, on that resource only", () => {
    expect(can(["robots:*"], "robots", "manage")).toBe(true);
    expect(can(["robots:*"], "robots", "diagnose")).toBe(true);
    expect(can(["robots:*"], "documents", "create")).toBe(false);
  });

  it("grants an action wildcard on any resource, for that action only", () => {
    expect(can(["*:read"], "cases", "read")).toBe(true);
    expect(can(["*:read"], "documents", "create")).toBe(false);
  });

  it("grants everything to the full wildcard (an admin's list)", () => {
    const admin = ["*:*", "robots:manage"];
    expect(can(admin, "tasks", "complete_escalated")).toBe(true);
    expect(can(admin, "documents", "create")).toBe(true);
    expect(can(admin, "anything", "new")).toBe(true);
  });

  it("refuses when nothing matches", () => {
    expect(can(["cases:read", "robots:read"], "documents", "create")).toBe(false);
    expect(can(["tasks:complete"], "tasks", "complete_escalated")).toBe(false);
    expect(can([], "cases", "read")).toBe(false);
    expect(can(null, "cases", "read")).toBe(false);
    expect(can(undefined, "cases", "read")).toBe(false);
  });

  it("never treats a prefix or a malformed string as a grant", () => {
    expect(can(["task:complete"], "tasks", "complete")).toBe(false);
    expect(can(["tasks:complete_escalated"], "tasks", "complete")).toBe(false);
    expect(can(["*"], "cases", "read")).toBe(false);
    expect(can(["cases"], "cases", "read")).toBe(false);
    expect(can([":read", "cases:"], "cases", "read")).toBe(false);
    expect(can(["cases:read:extra"], "cases", "read")).toBe(false);
  });
});

describe("canPermission", () => {
  it("reads a resource:action string", () => {
    expect(canPermission(["*:*"], "robots:diagnose")).toBe(true);
    expect(canPermission(["robots:diagnose"], "robots:diagnose")).toBe(true);
    expect(canPermission(["cases:read"], "robots:diagnose")).toBe(false);
    expect(canPermission(["*:*"], "robots")).toBe(false);
  });
});
