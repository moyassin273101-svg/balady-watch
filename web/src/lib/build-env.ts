/**
 * NEXT_PUBLIC_* URLs a production build cannot do without. They are inlined into the bundle
 * and written into the Content-Security-Policy at `next build` (docs/SECURITY_HEADERS.md):
 * - NEXT_PUBLIC_API_URL: without it the app calls the development default (127.0.0.1:8000);
 * - NEXT_PUBLIC_S3_URL: without it `img-src` has no S3 origin and robot screenshots are
 *   blocked by the CSP.
 * The fix is to set them and build again, never to loosen the CSP.
 */
export const REQUIRED_BUILD_ENV = ["NEXT_PUBLIC_API_URL", "NEXT_PUBLIC_S3_URL"] as const;

type Env = Record<string, string | undefined>;

/** Required variables that are unset or blank. */
export function missingBuildEnv(env: Env): string[] {
  return REQUIRED_BUILD_ENV.filter((name) => !env[name]?.trim());
}

/** Throws (stopping `next build`) when a required variable is missing. */
export function assertBuildEnv(env: Env): void {
  const missing = missingBuildEnv(env);
  if (missing.length === 0) return;
  throw new Error(
    `Production build refused: ${missing.join(", ")} ${missing.length === 1 ? "is" : "are"} not set. ` +
      "Set them in web/.env.local (see web/.env.example) or the build environment, then run " +
      "`npm run build` again. They are fixed into the bundle and the Content-Security-Policy at " +
      "build time; without NEXT_PUBLIC_S3_URL the CSP blocks robot screenshots " +
      "(web/docs/SECURITY_HEADERS.md).",
  );
}
