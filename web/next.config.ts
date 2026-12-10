import type { NextConfig } from "next";
import { PHASE_PRODUCTION_BUILD } from "next/constants";

import { assertBuildEnv } from "./src/lib/build-env";
import { API_URL, KEYCLOAK_URL, S3_URL } from "./src/lib/endpoints";
import { securityHeaders } from "./src/lib/security-headers";

export const baseConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // No X-Powered-By: Next.js (OWASP: do not advertise the framework; flagged by ZAP).
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Written into the build: changing NEXT_PUBLIC_* URLs needs a new `npm run build`.
  async headers() {
    const origins = { apiUrl: API_URL, keycloakUrl: KEYCLOAK_URL, s3Url: S3_URL };
    const dev = process.env.NODE_ENV === "development";
    return [{ source: "/(.*)", headers: securityHeaders(origins, dev) }];
  },
};

/** `next build` stops here if a required NEXT_PUBLIC_* URL is missing (src/lib/build-env.ts). */
export default function nextConfig(phase: string): NextConfig {
  if (phase === PHASE_PRODUCTION_BUILD) assertBuildEnv(process.env);
  return baseConfig;
}
