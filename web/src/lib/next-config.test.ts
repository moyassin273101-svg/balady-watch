import { PHASE_DEVELOPMENT_SERVER, PHASE_PRODUCTION_BUILD, PHASE_PRODUCTION_SERVER } from "next/constants";
import { afterEach, describe, expect, it, vi } from "vitest";

import loadConfig, { baseConfig as nextConfig } from "../../next.config";

describe("next.config", () => {
  it("does not send X-Powered-By", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });

  it("sends the security headers on every route", async () => {
    const rules = (await nextConfig.headers?.()) ?? [];
    expect(rules).toHaveLength(1);
    expect(rules[0].source).toBe("/(.*)");
    const keys = rules[0].headers.map((h) => h.key);
    expect(keys).toEqual([
      "Content-Security-Policy",
      "X-Content-Type-Options",
      "Referrer-Policy",
      "Permissions-Policy",
    ]);
  });

  it("does not send Cross-Origin-Embedder-Policy (it would block the silent renew iframe)", async () => {
    const rules = (await nextConfig.headers?.()) ?? [];
    const keys = rules.flatMap((r) => r.headers.map((h) => h.key.toLowerCase()));
    expect(keys).not.toContain("cross-origin-embedder-policy");
  });
});

describe("next.config build-time env check", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("refuses a production build without NEXT_PUBLIC_S3_URL", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com");
    vi.stubEnv("NEXT_PUBLIC_S3_URL", "");
    expect(() => loadConfig(PHASE_PRODUCTION_BUILD)).toThrow(/NEXT_PUBLIC_S3_URL is not set/);
  });

  it("builds when both URLs are set", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com");
    vi.stubEnv("NEXT_PUBLIC_S3_URL", "https://s3.example.com");
    expect(loadConfig(PHASE_PRODUCTION_BUILD)).toBe(nextConfig);
  });

  it("does not check in development or at `next start` (the URLs are already in the build)", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "");
    vi.stubEnv("NEXT_PUBLIC_S3_URL", "");
    expect(loadConfig(PHASE_DEVELOPMENT_SERVER)).toBe(nextConfig);
    expect(loadConfig(PHASE_PRODUCTION_SERVER)).toBe(nextConfig);
  });
});
