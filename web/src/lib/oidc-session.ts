import { InMemoryWebStorage, WebStorageStateStore, type User, type UserManagerSettings } from "oidc-client-ts";

/**
 * Where the browser session lives (owner decision, 2026-12-13): **the user's tokens are in
 * memory only**, never in localStorage, sessionStorage or a cookie of this app.
 *
 * - `userStore` (access, refresh and id token) is an in-memory store: it dies with the page.
 * - `stateStore` holds only the short-lived sign-in state (PKCE verifier, `state`, the return
 *   path). It has to survive the redirect to Keycloak and back, so it is in sessionStorage
 *   (per tab) and is removed when the sign-in ends: by the library for the answered request,
 *   and by `clearSigninState` for anything left over.
 * - After a reload the memory is empty: `restoreUser` signs in again silently (hidden iframe,
 *   `prompt=none`) from Keycloak's own SSO session cookie, which this app cannot read.
 */

/** oidc-client-ts prefixes every key it writes with this. */
const OIDC_KEY_PREFIX = "oidc.";
/** Keys under which older builds kept the user (tokens) in web storage. */
const LEGACY_USER_PREFIX = "oidc.user:";

export interface OidcEnv {
  origin: string;
  authority: string;
  clientId: string;
  /** The tab's sessionStorage: sign-in state only. */
  sessionStorage: Storage;
}

export function buildOidcSettings(env: OidcEnv): UserManagerSettings {
  return {
    authority: env.authority,
    client_id: env.clientId,
    redirect_uri: `${env.origin}/auth/callback`,
    post_logout_redirect_uri: `${env.origin}/dashboard`,
    silent_redirect_uri: `${env.origin}/auth/silent-callback`,
    response_type: "code",
    scope: "openid profile email",
    automaticSilentRenew: true,
    userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
    stateStore: new WebStorageStateStore({ store: env.sessionStorage }),
  };
}

function removeKeys(storage: Storage, prefix: string): void {
  const keys: string[] = [];
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key?.startsWith(prefix)) keys.push(key);
  }
  for (const key of keys) storage.removeItem(key);
}

/** Remove what is left of a finished sign-in (PKCE verifier, state) from the tab's storage. */
export function clearSigninState(storage: Storage): void {
  removeKeys(storage, OIDC_KEY_PREFIX);
}

/** Remove a user (tokens) that an older build of this app left in web storage. */
export function purgeStoredUsers(...storages: Storage[]): void {
  for (const storage of storages) removeKeys(storage, LEGACY_USER_PREFIX);
}

/** The part of UserManager `restoreUser` needs. */
export interface SessionManager {
  getUser(): Promise<User | null>;
  signinSilent(): Promise<User | null>;
}

/**
 * The signed-in user: the one in memory, else (after a reload, or in a new tab) a silent
 * sign-in through Keycloak's SSO session. Null when Keycloak has no session, the iframe is
 * blocked or times out: the caller shows the normal sign-in screen. Never throws.
 */
export async function restoreUser(manager: SessionManager, sessionStorage: Storage): Promise<User | null> {
  const current = await manager.getUser();
  if (current) return current;
  try {
    return await manager.signinSilent();
  } catch {
    clearSigninState(sessionStorage);
    return null;
  }
}
