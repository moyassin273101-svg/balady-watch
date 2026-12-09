import type { NextConfig } from "next";

import { API_URL, KEYCLOAK_URL, S3_URL } from "./src/lib/endpoints";
import { securityHeaders } from "./src/lib/security-headers";

const nextConfig: NextConfig = {
  /* config options here */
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

export default nextConfig;
