"use client";

import { useCallback, useEffect, useState } from "react";

export interface Loaded<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Run an async read when the component mounts and whenever `key` changes; `reload` runs it
 * again. Nothing is cached between mounts (used for answers that must be fresh, such as a
 * license's documents). A result that arrives after the key changed is dropped.
 */
export function useLoad<T>(load: () => Promise<T>, key: string): Loaded<T> {
  const [state, setState] = useState<{ key: string; data: T | null; error: Error | null }>({ key: "", data: null, error: null });
  const [round, setRound] = useState(0);

  useEffect(() => {
    let current = true;
    load().then(
      (data) => current && setState({ key, data, error: null }),
      (cause: unknown) => current && setState({ key, data: null, error: cause instanceof Error ? cause : new Error(String(cause)) }),
    );
    return () => {
      current = false;
    };
    // `load` is a new function on every render; `key` says when the question changed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, round]);

  const reload = useCallback(() => {
    setState((old) => ({ ...old, key: "" }));
    setRound((n) => n + 1);
  }, []);
  const fresh = state.key === key;
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, loading: !fresh, reload };
}
