import { describe, expect, it } from "vitest";

import { NAV_ITEMS, visibleNavItems } from "./nav";

const hrefs = (permissions: string[]): string[] => visibleNavItems(permissions).map((item) => item.href);

describe("visibleNavItems", () => {
  it("hides /robots without robots:diagnose", () => {
    expect(hrefs(["cases:read"])).not.toContain("/robots");
    expect(hrefs([])).not.toContain("/robots");
  });

  it("shows /robots with robots:diagnose", () => {
    expect(hrefs(["robots:diagnose"])).toContain("/robots");
  });

  it("keeps links without a permission for everyone", () => {
    const open = NAV_ITEMS.filter((item) => !item.permission).map((item) => item.href);
    expect(hrefs([])).toEqual(open);
  });
});
