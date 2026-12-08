/**
 * Base URLs of the services the browser talks to, from the NEXT_PUBLIC_* environment.
 * Shared by the clients (api.ts, oidc.ts) and the Content-Security-Policy
 * (security-headers.ts), so the policy always allows exactly the URLs the code calls.
 *
 * NEXT_PUBLIC_* values are inlined at build time: a change needs a new `npm run build`.
 */

/** The FastAPI base URL; the API contract is ../openapi.json. */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/** Keycloak base URL (the realm is appended by oidc.ts). */
export const KEYCLOAK_URL = process.env.NEXT_PUBLIC_KEYCLOAK_URL ?? "http://localhost:8180";

/** S3 endpoint of presigned robot screenshots; unset = no extra image origin. */
export const S3_URL = process.env.NEXT_PUBLIC_S3_URL ?? "";
