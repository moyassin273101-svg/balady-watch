/**
 * Security headers of every page (OWASP Secure Headers, OWASP CSP Cheat Sheet), set by
 * next.config.ts. Every origin comes from the environment (endpoints.ts) except Robot JS,
 * which is fixed by the SDK. Nothing third-party is allowed: UiPath's Application
 * Insights telemetry is off in code (robot-js.ts) and also blocked here.
 *
 * next.config headers are written into the build: a change to these URLs needs a new
 * `npm run build` (see web/docs/SECURITY_HEADERS.md).
 */

export interface CspOrigins {
  apiUrl: string;
  keycloakUrl: string;
  /** Presigned robot screenshots; empty = no extra image origin. */
  s3Url: string;
}

/**
 * Robot JS (@uipath/robot 1.3.3, utils/constants.js): the SDK asks
 * http://localhost:2323/GetPort, then sends every call to http://localhost:<port> where
 * the port is chosen by the local robot listener at run time. The host is fixed; only
 * the port is a wildcard.
 */
export const ROBOT_JS_SOURCE = "http://localhost:*";

/** The origin (scheme://host[:port]) of a URL; throws on a malformed one so a bad
 * NEXT_PUBLIC_* value fails the build instead of shipping a broken policy. */
export function originOf(name: string, url: string): string {
  try {
    return new URL(url).origin;
  } catch {
    throw new Error(`${name} is not a valid URL: ${JSON.stringify(url)}`);
  }
}

/**
 * The Content-Security-Policy value.
 *
 * script-src keeps 'unsafe-inline' because Next.js prerendered pages carry inline
 * bootstrap scripts (self.__next_f.push); the nonce-based policy (proxy.ts) is a
 * separate change before the pilot. 'unsafe-eval' (React debugging) and
 * style-src 'unsafe-inline' (dev CSS injection) are added in development only.
 */
export function buildCsp(origins: CspOrigins, dev: boolean): string {
  const api = originOf("NEXT_PUBLIC_API_URL", origins.apiUrl);
  const keycloak = originOf("NEXT_PUBLIC_KEYCLOAK_URL", origins.keycloakUrl);
  const s3 = origins.s3Url ? originOf("NEXT_PUBLIC_S3_URL", origins.s3Url) : null;
  const directives: [string, string[]][] = [
    ["default-src", ["'self'"]],
    ["script-src", ["'self'", "'unsafe-inline'", ...(dev ? ["'unsafe-eval'"] : [])]],
    // blob: = the Robot JS consent dialog's stylesheet.
    ["style-src", ["'self'", "blob:", ...(dev ? ["'unsafe-inline'"] : [])]],
    ["img-src", ["'self'", ...(s3 ? [s3] : [])]],
    ["font-src", ["'self'"]],
    ["connect-src", ["'self'", api, keycloak, ROBOT_JS_SOURCE]],
    // 'self' = /auth/silent-callback after Keycloak's redirect; blob: = Robot JS consent.
    ["frame-src", ["'self'", keycloak, "blob:"]],
    // 'self', not 'none': the silent renew frames our own /auth/silent-callback.
    ["frame-ancestors", ["'self'"]],
    ["object-src", ["'none'"]],
    ["base-uri", ["'self'"]],
    ["form-action", ["'self'", keycloak]],
  ];
  return directives.map(([name, sources]) => `${name} ${unique(sources).join(" ")}`).join("; ");
}

export interface Header {
  key: string;
  value: string;
}

export function securityHeaders(origins: CspOrigins, dev: boolean): Header[] {
  return [
    { key: "Content-Security-Policy", value: buildCsp(origins, dev) },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  ];
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}
