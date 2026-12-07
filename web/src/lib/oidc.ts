"use client";

import { UserManager, WebStorageStateStore } from "oidc-client-ts";

/**
 * Keycloak OIDC client for the browser (Authorization Code + PKCE, handled by
 * oidc-client-ts). Tokens live in sessionStorage so they are gone when the tab closes,
 * and are renewed silently in a hidden iframe while the Keycloak SSO session is alive.
 */
const KEYCLOAK_URL = process.env.NEXT_PUBLIC_KEYCLOAK_URL ?? "http://localhost:8180";
const KEYCLOAK_REALM = process.env.NEXT_PUBLIC_KEYCLOAK_REALM ?? "deraah";
const KEYCLOAK_CLIENT_ID = process.env.NEXT_PUBLIC_KEYCLOAK_CLIENT_ID ?? "balady-web";

let manager: UserManager | null = null;

/** The UserManager is browser-only; callers must handle `null` during prerender. */
export function getUserManager(): UserManager | null {
  if (typeof window === "undefined") return null;
  manager ??= new UserManager({
    authority: `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}`,
    client_id: KEYCLOAK_CLIENT_ID,
    redirect_uri: `${window.location.origin}/auth/callback`,
    post_logout_redirect_uri: `${window.location.origin}/dashboard`,
    silent_redirect_uri: `${window.location.origin}/auth/silent-callback`,
    response_type: "code",
    scope: "openid profile email",
    automaticSilentRenew: true,
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
    stateStore: new WebStorageStateStore({ store: window.sessionStorage }),
  });
  return manager;
}

/** A fresh access token, renewing silently when the current one has expired. */
export async function getAccessToken(): Promise<string | null> {
  const userManager = getUserManager();
  if (!userManager) return null;
  let user = await userManager.getUser();
  if (!user) return null;
  if (user.expired) {
    try {
      user = await userManager.signinSilent();
    } catch {
      await userManager.removeUser();
      return null;
    }
  }
  return user?.access_token ?? null;
}
