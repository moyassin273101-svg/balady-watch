/** True for the OIDC callback routes, which must not run AuthProvider's side effects. */
export function isAuthRoute(pathname: string): boolean {
  return pathname === "/auth" || pathname.startsWith("/auth/");
}
