"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { usePathname } from "next/navigation";

import { getMe, SERVER_DOWN_MESSAGE } from "@/lib/api";
import { watchSession } from "@/lib/auth-session";
import { clearSigninLeftovers, getUserManager, restoreSession } from "@/lib/oidc";
import { isAuthRoute, returnPath } from "@/lib/oidc-routes";
import type { MeOut } from "@/types";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: MeOut | null;
  error: string | null;
  login: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<MeOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadUser = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    try {
      // Tokens live in memory only: after a reload this signs in again silently (Keycloak's
      // SSO session), and the app stays on its loading screen meanwhile.
      const token = await restoreSession();
      if (!token?.access_token) {
        setUser(null);
        setStatus("unauthenticated");
        return;
      }
      const me = await getMe();
      setUser(me);
      setError(null);
      setStatus("authenticated");
    } catch (cause) {
      // apiFetch already renewed, retried and cleared the session on a real 401.
      const message = cause instanceof Error ? cause.message : SERVER_DOWN_MESSAGE;
      setUser(null);
      setError(message);
      setStatus("unauthenticated");
    }
  }, []);

  // Re-run when the page moves off /auth/callback (a client-side navigation): see watchSession.
  const onAuthRoute = isAuthRoute(usePathname());

  useEffect(() => {
    const userManager = getUserManager();
    if (!userManager) return;
    return watchSession(
      onAuthRoute ? "/auth" : window.location.pathname,
      userManager.events,
      {
        load: () => void loadUser(),
        unloaded: () => {
          setUser(null);
          setStatus("unauthenticated");
        },
        silentRenewError: () => {
          setUser(null);
          setError("تعذّر تجديد الجلسة. سجّل الدخول من جديد.");
          setStatus("unauthenticated");
        },
        unauthenticated: () => {
          setUser(null);
          setError("انتهت جلستك أو انتهت صلاحيتها. سجّل الدخول من جديد.");
          setStatus("unauthenticated");
        },
      },
      window,
    );
  }, [loadUser, onAuthRoute]);

  const login = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    await userManager.signinRedirect({ state: returnPath(window.location) });
  }, []);

  const logout = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    const current = await userManager.getUser();
    await userManager.removeUser();
    clearSigninLeftovers();
    setUser(null);
    setStatus("unauthenticated");
    // Ends the Keycloak SSO session too, so a reload cannot sign in silently again.
    await userManager.signoutRedirect({ id_token_hint: current?.id_token });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, error, login, logout }),
    [status, user, error, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
