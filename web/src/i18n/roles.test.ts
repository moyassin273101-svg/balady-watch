import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import ar from "./ar.json";

/** The role names the backend grants (app/authz.py ROLES): each needs an Arabic label in the header. */
function backendRoles(): string[] {
  const source = readFileSync(join(__dirname, "..", "..", "..", "app", "authz.py"), "utf-8");
  const block = /ROLES: dict\[str, str\] = \{([\s\S]*?)\n\}/.exec(source)?.[1] ?? "";
  return [...block.matchAll(/^\s*"([a-z_]+)":/gm)].map((match) => match[1]);
}

describe("role labels", () => {
  it("every role of the backend has an Arabic label", () => {
    const roles = backendRoles();
    expect(roles).toContain("robot_operator");
    const labels = ar.roles as Record<string, string>;
    expect(roles.filter((role) => !labels[role])).toEqual([]);
  });
});
