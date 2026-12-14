import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { createClient } from "@hey-api/openapi-ts";
import { expect, it } from "vitest";

import config from "../../openapi-ts.config";

const here = (path: string): string => fileURLToPath(new URL(path, import.meta.url));
const text = (path: string): string => readFileSync(path, "utf8").replace(/\r\n/g, "\n");

/**
 * The committed Zod schemas are the ones `pnpm run gen:zod` writes from ../openapi.json.
 * When this fails: the contract changed (or the file was edited by hand); run
 * `pnpm run gen:api` and `pnpm run gen:zod` in web/ and commit the result.
 */
it("schemas/generated/zod.gen.ts is up to date with openapi.json", async () => {
  const out = mkdtempSync(join(tmpdir(), "gen-zod-"));
  try {
    await createClient({
      ...config,
      input: here("../../../openapi.json"),
      output: { path: out, clean: true },
      logs: { level: "silent", file: false },
    });
    expect(text(join(out, "zod.gen.ts"))).toBe(text(here("./generated/zod.gen.ts")));
    // The folder holds what the generator writes and nothing else (the file-size hook
    // exempts `*.gen.ts` there, so no hand-written file may hide under that name).
    expect(readdirSync(here("./generated")).sort()).toEqual(readdirSync(out).sort());
  } finally {
    rmSync(out, { recursive: true, force: true });
  }
}, 30_000);
