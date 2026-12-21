import { readFileSync, readdirSync, existsSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { describe, expect, it } from "vitest";

import ar from "@/i18n/ar.json";
import { PAGE_TITLE_KEYS, layoutMetadata, pageMetadata, rootTitle, type TitledRoute } from "./page-titles";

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
      const read = (file: string): string => (existsSync(join(dir, file)) ? readFileSync(join(dir, file), "utf8") : "");
      const named = read("page.tsx").includes(`pageMetadata("${route as TitledRoute}")`) ||
        read("layout.tsx").includes(`layoutMetadata("${route as TitledRoute}")`);
      expect(named, route).toBe(true);
    }
  });

  it("keeps the template under a layout that names its page (/assets/[id] under /assets)", () => {
    const title = layoutMetadata("/assets").title as { default: string; template: string };
    expect(title.default).toBe("الأصول");
    expect(title.template.replace("%s", pageMetadata("/assets/[id]").title as string)).toBe("تفاصيل الأصل | متابعة التراخيص | درعة");
  });

  it("no layout names a page with a plain title (it would cut the template off)", () => {
    for (const route of pageRoutes(APP)) {
      const layout = join(APP, ...route.split("/").filter(Boolean), "layout.tsx");
      if (route !== "/" && existsSync(layout)) expect(readFileSync(layout, "utf8"), route).not.toContain("pageMetadata(");
    }
  });
});
