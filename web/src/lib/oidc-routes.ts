/** True for the OIDC callback routes, which must not run AuthProvider's side effects. */
export function isAuthRoute(pathname: string): boolean {
  return pathname === "/auth" || pathname.startsWith("/auth/");
}

/**
 * Where sign-in returns to: the current path with its query, so an email link
 * (`/tasks/open?token=…`) is opened after the Keycloak round-trip. The value is kept only
 * in oidc-client-ts's sign-in state (sessionStorage), which the callback removes
 * (lib/oidc-session.ts).
 */
export function returnPath(location: Pick<Location, "pathname" | "search">): string {
  return location.pathname + location.search;
}

/** The callback's target: a same-origin path from the sign-in state, else the dashboard. */
export function safeReturnTo(state: unknown): string {
  if (typeof state !== "string" || !state.startsWith("/") || state.startsWith("//")) return "/dashboard";
  return isAuthRoute(state.split(/[?#]/, 1)[0]) ? "/dashboard" : state;
}
