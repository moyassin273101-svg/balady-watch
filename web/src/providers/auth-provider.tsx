"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { getMe, SERVER_DOWN_MESSAGE } from "@/lib/api";
import { getUserManager } from "@/lib/oidc";
import { isAuthRoute } from "@/lib/oidc-routes";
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
      const token = await userManager.getUser();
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

  useEffect(() => {
    const userManager = getUserManager();
    if (!userManager) return;
    // /auth/* pages (callback, silent-callback iframe) are driven by oidc-client-ts alone:
    // running loadUser or the session events there could clear the shared session.
    if (isAuthRoute(window.location.pathname)) return;
    // Load after the current tick so the effect body does not set state synchronously.
    const initial = window.setTimeout(() => {
      void loadUser();
    }, 0);

    const onUserLoaded = () => {
      void loadUser();
    };
    const onUserUnloaded = () => {
      setUser(null);
      setStatus("unauthenticated");
    };
    const onSilentRenewError = () => {
      setUser(null);
      setError("تعذّر تجديد الجلسة. سجّل الدخول من جديد.");
      setStatus("unauthenticated");
    };

    const removeLoaded = userManager.events.addUserLoaded(onUserLoaded);
    const removeUnloaded = userManager.events.addUserUnloaded(onUserUnloaded);
    const removeSilentError = userManager.events.addSilentRenewError(onSilentRenewError);

    const onAuthUnauthenticated = () => {
      setUser(null);
      setError("انتهت جلستك أو انتهت صلاحيتها. سجّل الدخول من جديد.");
      setStatus("unauthenticated");
    };
    window.addEventListener("auth:unauthenticated", onAuthUnauthenticated);

    return () => {
      window.clearTimeout(initial);
      removeLoaded();
      removeUnloaded();
      removeSilentError();
      window.removeEventListener("auth:unauthenticated", onAuthUnauthenticated);
    };
  }, [loadUser]);

  const login = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    // Keep the query (the email link's ?token=…) so /tasks/open resolves it after sign-in.
    await userManager.signinRedirect({ state: window.location.pathname + window.location.search });
  }, []);

  const logout = useCallback(async () => {
    const userManager = getUserManager();
    if (!userManager) return;
    const current = await userManager.getUser();
    await userManager.removeUser();
    setUser(null);
    setStatus("unauthenticated");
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
