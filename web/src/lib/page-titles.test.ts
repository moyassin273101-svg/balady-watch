import { readFileSync, readdirSync, existsSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { describe, expect, it } from "vitest";

import ar from "@/i18n/ar.json";
import { PAGE_TITLE_KEYS, pageMetadata, rootTitle, type TitledRoute } from "./page-titles";

const APP = join(process.cwd(), "src", "app");
/** Pages with no name of their own: the sign-in callbacks show the app's name alone. */
const UNTITLED = new Set(["/auth/callback", "/auth/silent-callback"]);

function pageRoutes(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return pageRoutes(path);
    if (entry.name !== "page.tsx") return [];
    const route = relative(APP, dir).split(sep).join("/");
    return [`/${route}`];
  });
}

function lookup(key: string): unknown {
  return key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], ar);
}

describe("browser tab titles", () => {
  it("puts the page's name before the app's name", () => {
    const { default: name, template } = rootTitle();
    expect(name).toBe("متابعة التراخيص | درعة");
    expect(template.replace("%s", pageMetadata("/cases").title as string)).toBe("الحالات | متابعة التراخيص | درعة");
  });

  it("has an Arabic name for every titled page", () => {
    for (const [route, key] of Object.entries(PAGE_TITLE_KEYS)) {
      expect(typeof lookup(key), `${route} → ${key}`).toBe("string");
    }
  });

  it("names every page, in its page.tsx or (client pages) its layout.tsx", () => {
    for (const route of pageRoutes(APP).filter((r) => r !== "/" && !UNTITLED.has(r))) {
      expect(Object.keys(PAGE_TITLE_KEYS), route).toContain(route);
      const dir = join(APP, ...route.split("/").filter(Boolean));
      const files = ["page.tsx", "layout.tsx"].map((f) => join(dir, f)).filter((f) => existsSync(f));
      const source = files.map((f) => readFileSync(f, "utf8")).join("\n");
      expect(source, route).toContain(`pageMetadata("${route as TitledRoute}")`);
    }
  });
});
