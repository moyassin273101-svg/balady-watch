import { readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// Belt and braces next to the eslint no-restricted-syntax rule: this fails in `npm test`
// even when lint is skipped. Line based on purpose: a call split over lines is lint's job.
const SRC = fileURLToPath(new URL("..", import.meta.url));
const ALLOWED = ["lib/datetime.ts"];
// `new Date(<anything>)` or `Date.parse(`; `new Date()` (now) is allowed.
const DIRECT_PARSE = /new\s+Date\s*\(\s*[^)\s]|Date\.parse\s*\(/;

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) && !entry.name.endsWith(".d.ts") ? [path] : [];
  });
}

describe("API dates are parsed only in lib/datetime.ts", () => {
  it("finds no new Date(value) or Date.parse outside the helper", () => {
    const offenders = sourceFiles(SRC)
      .map((path) => relative(SRC, path).split(sep).join("/"))
      .filter((path) => !ALLOWED.includes(path))
      .flatMap((path) =>
        readFileSync(join(SRC, path), "utf8")
          .split("\n")
          .map((line, i) => (DIRECT_PARSE.test(line) ? `${path}:${i + 1}: ${line.trim()}` : null))
          .filter((hit): hit is string => hit !== null),
      );
    expect(offenders).toEqual([]);
  });

  it("would catch a direct parse", () => {
    expect(DIRECT_PARSE.test("const d = new Date(task.due_at);")).toBe(true);
    expect(DIRECT_PARSE.test("const ms = Date.parse(step.at);")).toBe(true);
    expect(DIRECT_PARSE.test("const [now] = useState(() => new Date());")).toBe(false);
  });
});
