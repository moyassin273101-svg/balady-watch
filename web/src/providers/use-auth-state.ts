"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { usePathname } from "next/navigation";

import { getMe, SERVER_DOWN_MESSAGE } from "@/lib/api";
import { watchSession } from "@/lib/auth-session";
import { clearSigninLeftovers, getUserManager, restoreSession } from "@/lib/oidc";
import { isAuthRoute, returnPath } from "@/lib/oidc-routes";
import type { MeOut } from "@/types";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

export interface AuthContextValue {
  status: AuthStatus;
  user: MeOut | null;
  error: string | null;
  login: () => Promise<void>;
  logout: () => Promise<void>;
}

interface Session {
  status: AuthStatus;
  user: MeOut | null;
  error: string | null;
}

const SIGNED_OUT: Session = { status: "unauthenticated", user: null, error: null };
const RENEW_FAILED = "تعذّر تجديد الجلسة. سجّل الدخول من جديد.";
const SESSION_ENDED = "انتهت جلستك أو انتهت صلاحيتها. سجّل الدخول من جديد.";

/**
 * The session of this page. Tokens live in memory only (lib/oidc-session.ts): after a reload
 * `restoreSession` signs in again silently through Keycloak's SSO session, and the status
 * stays "loading" (the app's loading screen) until that is settled.
 */
async function readSession(): Promise<Session> {
  try {
    const token = await restoreSession();
    if (!token?.access_token) return SIGNED_OUT;
    return { status: "authenticated", user: await getMe(), error: null };
  } catch (cause) {
    // apiFetch already renewed, retried and cleared the session on a real 401.
    return { ...SIGNED_OUT, error: cause instanceof Error ? cause.message : SERVER_DOWN_MESSAGE };
  }
}

async function login(): Promise<void> {
  await getUserManager()?.signinRedirect({ state: returnPath(window.location) });
}

/** State and actions behind AuthProvider. */
export function useAuthState(): AuthContextValue {
  const [session, setSession] = useState<Session>({ status: "loading", user: null, error: null });

  // Re-run when the page moves off /auth/callback (a client-side navigation): see watchSession.
  const onAuthRoute = isAuthRoute(usePathname());

  useEffect(() => {
    const userManager = getUserManager();
    if (!userManager) return;
    return watchSession(
      onAuthRoute ? "/auth" : window.location.pathname,
      userManager.events,
      {
        load: () => void readSession().then(setSession),
        unloaded: () => setSession(SIGNED_OUT),
        silentRenewError: () => setSession({ ...SIGNED_OUT, error: RENEW_FAILED }),
        unauthenticated: () => setSession({ ...SIGNED_OUT, error: SESSION_ENDED }),
      },
      window,
    );
  }, [onAuthRoute]);

  const logout = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    const current = await userManager.getUser();
    await userManager.removeUser();
    clearSigninLeftovers();
    setSession(SIGNED_OUT);
    // Ends the Keycloak SSO session too, so a reload cannot sign in silently again.
    await userManager.signoutRedirect({ id_token_hint: current?.id_token });
  }, []);

  return useMemo<AuthContextValue>(() => ({ ...session, login, logout }), [session, logout]);
}
