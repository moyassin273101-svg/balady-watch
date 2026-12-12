import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { API_BASE, API_PREFIX, API_URL } from "./endpoints";

const OPENAPI = fileURLToPath(new URL("../../../openapi.json", import.meta.url));

describe("API base path", () => {
  it("every request goes to the versioned API under the configured origin", () => {
    expect(API_PREFIX).toBe("/api/v1");
    expect(API_BASE).toBe(`${API_URL.replace(/\/+$/, "")}/api/v1`);
    expect(API_BASE).not.toContain("//api");
  });

  it("matches the contract: every route in openapi.json lives under API_PREFIX", () => {
    const paths = Object.keys(JSON.parse(readFileSync(OPENAPI, "utf8")).paths as Record<string, unknown>);
    expect(paths.length).toBeGreaterThan(0);
    expect(paths.filter((path) => !path.startsWith(`${API_PREFIX}/`))).toEqual([]);
  });
});
