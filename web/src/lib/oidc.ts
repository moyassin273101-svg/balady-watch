"use client";

import { UserManager, type User } from "oidc-client-ts";

import { KEYCLOAK_URL } from "./endpoints";
import { buildOidcSettings, clearSigninState, purgeStoredUsers, restoreUser } from "./oidc-session";
import { singleFlight } from "./single-flight";

/**
 * Keycloak OIDC client for the browser (Authorization Code + PKCE, handled by
 * oidc-client-ts). The user's tokens are kept in memory only (lib/oidc-session.ts): a reload
 * or a new tab signs in again silently while the Keycloak SSO session is alive.
 */
const KEYCLOAK_REALM = process.env.NEXT_PUBLIC_KEYCLOAK_REALM ?? "deraah";
const KEYCLOAK_CLIENT_ID = process.env.NEXT_PUBLIC_KEYCLOAK_CLIENT_ID ?? "balady-web";

let manager: UserManager | null = null;

/** The UserManager is browser-only; callers must handle `null` during prerender. */
export function getUserManager(): UserManager | null {
  if (typeof window === "undefined") return null;
  if (!manager) {
    purgeStoredUsers(window.sessionStorage, window.localStorage);
    manager = new UserManager(
      buildOidcSettings({
        origin: window.location.origin,
        authority: `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}`,
        clientId: KEYCLOAK_CLIENT_ID,
        sessionStorage: window.sessionStorage,
      }),
    );
  }
  return manager;
}

/**
 * The user of this page: from memory, else a silent sign-in (after a reload or in a new
 * tab). Null = show the sign-in screen. Concurrent callers share one attempt.
 */
export const restoreSession: () => Promise<User | null> = singleFlight(async () => {
  const userManager = getUserManager();
  if (!userManager) return null;
  return restoreUser(userManager, window.sessionStorage);
});

/** Remove what a finished or failed sign-in left in the tab's storage (never a token). */
export function clearSigninLeftovers(): void {
  if (typeof window !== "undefined") clearSigninState(window.sessionStorage);
}

/**
 * Renew the session silently (hidden iframe) and return the new access token, or null
 * when Keycloak no longer has a session. Concurrent callers (several requests that got a
 * 401 or found an expired token at once) share a single renew.
 */
export const renewSilently: () => Promise<string | null> = singleFlight(async () => {
  const userManager = getUserManager();
  if (!userManager) return null;
  try {
    const user = await userManager.signinSilent();
    return user?.access_token ?? null;
  } catch {
    clearSigninLeftovers();
    return null;
  }
});

/** A fresh access token, renewing silently when the current one has expired. */
export async function getAccessToken(): Promise<string | null> {
  const userManager = getUserManager();
  if (!userManager) return null;
  const user = await userManager.getUser();
  if (!user) return null;
  if (!user.expired) return user.access_token;
  const renewed = await renewSilently();
  if (!renewed) await userManager.removeUser();
  return renewed;
}
