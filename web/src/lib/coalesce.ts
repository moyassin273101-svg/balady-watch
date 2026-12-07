/**
 * Coalesce bursts of calls into one trailing call after `waitMs` of quiet, e.g. the
 * stream's history replay on connect. `cancel()` drops a pending call (on unmount).
 */
export function coalesce(fn: () => void, waitMs: number): { call: () => void; cancel: () => void } {
  let timer: ReturnType<typeof setTimeout> | null = null;
  return {
    call: () => {
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        fn();
      }, waitMs);
    },
    cancel: () => {
      if (timer !== null) clearTimeout(timer);
      timer = null;
    },
  };
}
