import { describe, expect, it } from "vitest";

import { buildCsp, originOf, ROBOT_JS_SOURCE, securityHeaders } from "./security-headers";

const ORIGINS = {
  apiUrl: "https://api.balady.example/v1",
  keycloakUrl: "https://sso.balady.example",
  s3Url: "https://s3.balady.example",
};
const APP_INSIGHTS = /applicationinsights|visualstudio\.com|monitor\.azure\.com|aimon/i;

function directives(csp: string): Map<string, string[]> {
  return new Map(
    csp.split(";").map((part) => {
      const [name, ...sources] = part.trim().split(/\s+/);
      return [name, sources] as [string, string[]];
    }),
  );
}

const prod = directives(buildCsp(ORIGINS, false));
const dev = directives(buildCsp(ORIGINS, true));

describe("securityHeaders", () => {
  it("sets the CSP and the OWASP headers", () => {
    const headers = Object.fromEntries(securityHeaders(ORIGINS, false).map((h) => [h.key, h.value]));
    expect(headers["Content-Security-Policy"]).toBe(buildCsp(ORIGINS, false));
    expect(headers["X-Content-Type-Options"]).toBe("nosniff");
    expect(headers["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
    expect(headers["Permissions-Policy"]).toBe("camera=(), microphone=(), geolocation=()");
  });
});

describe("production CSP", () => {
  const csp = buildCsp(ORIGINS, false);

  it("has no 'unsafe-eval'", () => {
    expect(csp).not.toContain("'unsafe-eval'");
  });

  it("never allows * as a host; the only wildcard is the Robot JS port on localhost", () => {
    for (const sources of prod.values()) {
      for (const source of sources) {
        if (source === ROBOT_JS_SOURCE) continue;
        expect(source).not.toContain("*");
      }
    }
    expect(ROBOT_JS_SOURCE).toBe("http://localhost:*");
  });

  it("allows no Application Insights domain", () => {
    expect(csp).not.toMatch(APP_INSIGHTS);
  });

  it("lists only the origins of the table", () => {
    expect(prod.get("default-src")).toEqual(["'self'"]);
    expect(prod.get("connect-src")).toEqual([
      "'self'",
      "https://api.balady.example",
      "https://sso.balady.example",
      "http://localhost:*",
    ]);
    expect(prod.get("frame-src")).toEqual(["'self'", "https://sso.balady.example", "blob:"]);
    expect(prod.get("form-action")).toEqual(["'self'", "https://sso.balady.example"]);
    expect(prod.get("img-src")).toEqual(["'self'", "https://s3.balady.example"]);
    expect(prod.get("style-src")).toEqual(["'self'", "blob:"]);
    expect(prod.get("script-src")).toEqual(["'self'", "'unsafe-inline'"]);
  });

  it("lets our own pages frame /auth/silent-callback (frame-ancestors 'self')", () => {
    expect(prod.get("frame-ancestors")).toEqual(["'self'"]);
  });

  it("blocks plugins and base-tag hijacking", () => {
    expect(prod.get("object-src")).toEqual(["'none'"]);
    expect(prod.get("base-uri")).toEqual(["'self'"]);
  });

  it("adds no image origin when NEXT_PUBLIC_S3_URL is not set", () => {
    const noS3 = directives(buildCsp({ ...ORIGINS, s3Url: "" }, false));
    expect(noS3.get("img-src")).toEqual(["'self'"]);
  });
});

describe("development CSP", () => {
  it("adds 'unsafe-eval' and inline styles in development only", () => {
    expect(dev.get("script-src")).toContain("'unsafe-eval'");
    expect(dev.get("style-src")).toContain("'unsafe-inline'");
    expect(prod.get("script-src")).not.toContain("'unsafe-eval'");
    expect(prod.get("style-src")).not.toContain("'unsafe-inline'");
  });
});

describe("originOf", () => {
  it("keeps scheme, host and port, drops the path", () => {
    expect(originOf("X", "http://127.0.0.1:8000/api/")).toBe("http://127.0.0.1:8000");
  });

  it("fails loudly on a malformed URL", () => {
    expect(() => originOf("NEXT_PUBLIC_API_URL", "not a url")).toThrow(/NEXT_PUBLIC_API_URL/);
  });
});
