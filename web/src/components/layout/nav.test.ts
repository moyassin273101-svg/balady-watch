import { describe, expect, it } from "vitest";

import { NAV_ITEMS, visibleNavItems } from "./nav";

const hrefs = (permissions: string[]): string[] => visibleNavItems(permissions).map((item) => item.href);

/** What GET /me returns per role (app/authz.py POLICY). */
const ROLE = {
  admin: ["*:*", "robots:manage"],
  licensing_manager: [
    "approvals:decide", "assets:create", "assets:read", "branches:read", "cases:read", "checks:run",
    "documents:create", "legacy_jobs:read", "regions:read", "robots:cancel_any", "robots:diagnose",
    "robots:read", "tasks:complete", "tasks:complete_escalated", "tasks:read",
  ],
  branch_officer: [
    "assets:create", "assets:read", "branches:read", "cases:read", "documents:create", "robots:read",
    "tasks:complete", "tasks:read",
  ],
  accountant: [
    "assets:read", "branches:read", "cases:read", "documents:create", "robots:read", "tasks:complete", "tasks:read",
  ],
  robot_operator: ["assets:read", "branches:read", "cases:read", "robots:diagnose", "robots:read", "robots:run"],
  viewer: ["assets:read", "branches:read", "cases:read", "legacy_jobs:read", "regions:read", "robots:read"],
};

const DAILY = ["/dashboard", "/tasks", "/cases", "/assets", "/branches", "/calendar"];

describe("visibleNavItems", () => {
  it("shows every link to an admin (*:*)", () => {
    expect(hrefs(ROLE.admin)).toEqual(NAV_ITEMS.map((item) => item.href));
  });

  it("shows nothing to a user with no role", () => {
    expect(hrefs([])).toEqual([]);
  });

  it("hides «إدارة النظام» and «سجل الأحداث» from every role but the admin", () => {
    for (const role of ["licensing_manager", "branch_officer", "accountant", "robot_operator", "viewer"] as const) {
      expect(hrefs(ROLE[role])).not.toContain("/admin");
      expect(hrefs(ROLE[role])).not.toContain("/audit");
      expect(hrefs(ROLE[role])).not.toContain("/admin/robots");
      expect(hrefs(ROLE[role])).not.toContain("/reports");
    }
    expect(hrefs(["users:manage"])).toContain("/admin");
    expect(hrefs(["audit:read"])).toContain("/audit");
  });

  it("gives the licensing manager the daily pages and the robot diagnostics", () => {
    expect(hrefs(ROLE.licensing_manager).sort()).toEqual([...DAILY, "/robots"].sort());
  });

  it("gives the branch officer and the accountant the daily pages only", () => {
    expect(hrefs(ROLE.branch_officer).sort()).toEqual([...DAILY].sort());
    expect(hrefs(ROLE.accountant).sort()).toEqual([...DAILY].sort());
  });

  it("hides «مهامي» from roles without tasks:read (their API call would be refused)", () => {
    expect(hrefs(ROLE.viewer)).not.toContain("/tasks");
    expect(hrefs(ROLE.robot_operator)).not.toContain("/tasks");
    expect(hrefs(ROLE.robot_operator)).toContain("/robots");
    expect(hrefs(ROLE.viewer)).not.toContain("/robots");
  });

  it("understands resource wildcards", () => {
    expect(hrefs(["robots:*"])).toEqual(["/robots", "/admin/robots"]);
    expect(hrefs(["cases:*"])).toEqual(["/cases"]);
  });

  it("keeps the sidebar order", () => {
    const order = NAV_ITEMS.map((item) => item.href);
    const shown = hrefs(ROLE.licensing_manager);
    expect(shown).toEqual(order.filter((href) => shown.includes(href)));
  });
});
