import { isAuthRoute } from "./oidc-routes";

/** The oidc-client-ts events AuthProvider listens to (each `add*` returns its remover). */
export interface SessionEvents {
  addUserLoaded(cb: () => void): () => void;
  addUserUnloaded(cb: () => void): () => void;
  addSilentRenewError(cb: () => void): () => void;
}

export interface SessionHandlers {
  load: () => void;
  unloaded: () => void;
  silentRenewError: () => void;
  unauthenticated: () => void;
}

export interface SessionTimers {
  setTimeout(cb: () => void, ms: number): number;
  clearTimeout(id: number): void;
  addEventListener(type: string, cb: () => void): void;
  removeEventListener(type: string, cb: () => void): void;
}

/**
 * Start AuthProvider's session work for `pathname` and return its cleanup.
 *
 * /auth/* pages (callback, silent-callback iframe) are driven by oidc-client-ts alone, so
 * nothing starts there. AuthProvider re-runs this whenever the page moves between an auth
 * route and an app route: the callback leaves with a client-side `router.replace`, which keeps
 * the root layout mounted, so without that re-run the session was never loaded and the app
 * stayed on «جارٍ التحميل…» until a reload.
 */
export function watchSession(
  pathname: string,
  events: SessionEvents,
  handlers: SessionHandlers,
  timers: SessionTimers,
): () => void {
  if (isAuthRoute(pathname)) return () => {};
  // Load after the current tick so the effect body does not set state synchronously.
  const initial = timers.setTimeout(handlers.load, 0);
  const removeLoaded = events.addUserLoaded(handlers.load);
  const removeUnloaded = events.addUserUnloaded(handlers.unloaded);
  const removeSilentError = events.addSilentRenewError(handlers.silentRenewError);
  timers.addEventListener("auth:unauthenticated", handlers.unauthenticated);
  return () => {
    timers.clearTimeout(initial);
    removeLoaded();
    removeUnloaded();
    removeSilentError();
    timers.removeEventListener("auth:unauthenticated", handlers.unauthenticated);
  };
}
