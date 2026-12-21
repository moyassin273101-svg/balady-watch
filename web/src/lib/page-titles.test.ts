import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import ar from "@/i18n/ar.json";
import { PAGE_TITLE_KEYS, layoutMetadata, pageMetadata, rootTitle, type TitledRoute } from "./page-titles";

/** Resolved from this file, so the test reads the same folder wherever vitest runs from. */
const APP = fileURLToPath(new URL("../app", import.meta.url));
/** Pages with no name of their own: the sign-in callbacks show the app's name alone. */
const UNTITLED = new Set(["/auth/callback", "/auth/silent-callback"]);

/** Every route folder under app/ and the files Next reads in it. */
function routeDirs(dir: string): { route: string; dir: string }[] {
  const here = { route: `/${relative(APP, dir).split(sep).join("/")}`.replace(/\/$/, "") || "/", dir };
  const subdirs = readdirSync(dir, { withFileTypes: true }).filter((e) => e.isDirectory());
  return [here, ...subdirs.flatMap((e) => routeDirs(join(dir, e.name)))];
}

const read = (dir: string, file: string): string => (existsSync(join(dir, file)) ? readFileSync(join(dir, file), "utf8") : "");
/** The one exact line that names a route, not a mention in a comment or another call. */
const exportLine = (fn: "pageMetadata" | "layoutMetadata", route: string): RegExp =>
  new RegExp(`^export const metadata = ${fn}\\("${route.replace(/[[\]]/g, "\\$&")}"\\);$`, "m");

function lookup(key: string): unknown {
  return key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], ar);
}

describe("browser tab titles", () => {
  it("puts the page's name before the app's name", () => {
    const { default: name, template } = rootTitle();
    expect(name).toBe("متابعة التراخيص | درعة");
    expect(template.replace("%s", pageMetadata("/cases").title as string)).toBe("الحالات | متابعة التراخيص | درعة");
  });

  it("has a translation key in ar.json for every titled page", () => {
    for (const [route, key] of Object.entries(PAGE_TITLE_KEYS)) {
      expect(typeof lookup(key), `${route} → ${key}`).toBe("string");
    }
  });

  it("names every page with the exact export, in its page.tsx or (client pages) its layout.tsx", () => {
    const pages = routeDirs(APP).filter(({ route, dir }) => existsSync(join(dir, "page.tsx")) && route !== "/" && !UNTITLED.has(route));
    expect(pages.length).toBeGreaterThan(10);
    for (const { route, dir } of pages) {
      expect(Object.keys(PAGE_TITLE_KEYS), route).toContain(route);
      const named = exportLine("pageMetadata", route).test(read(dir, "page.tsx")) ||
        exportLine("layoutMetadata", route).test(read(dir, "layout.tsx"));
      expect(named, route).toBe(true);
    }
  });

  it("a layout that names its page passes the template on: layoutMetadata, never a plain title", () => {
    for (const { route, dir } of routeDirs(APP).filter((r) => r.route !== "/")) {
      const layout = read(dir, "layout.tsx");
      if (!layout.includes("metadata")) continue;
      expect(layout, route).toMatch(exportLine("layoutMetadata", route));
      expect(layout, route).not.toMatch(/\btitle\s*:/);
      expect(layout, route).not.toContain("pageMetadata(");
    }
  });

  it("keeps the template under such a layout (/assets/[id] under /assets)", () => {
    const title = layoutMetadata("/assets").title as { default: string; template: string };
    expect(title.default).toBe("الأصول");
    expect(title.template.replace("%s", pageMetadata("/assets/[id]" as TitledRoute).title as string)).toBe("تفاصيل الأصل | متابعة التراخيص | درعة");
  });
});
