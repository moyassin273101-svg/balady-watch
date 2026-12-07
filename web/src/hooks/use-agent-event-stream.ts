"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { buildAgentEvents } from "@/mocks/case-detail";
import type { CaseDetail, CaseEvent } from "@/types";

/** How often a new mock event arrives. */
const INTERVAL_MS = 2500;
const MAX_EVENTS = 12;

/**
 * A unique id that also works outside a secure context: `crypto.randomUUID` is
 * undefined on plain-HTTP origins, so fall back to a timestamp + random suffix.
 */
export function eventId(caseId: number, tick: number): string {
  const suffix =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
  return `${caseId}-live-${tick}-${suffix}`;
}

/**
 * Mock live agent feed for the case detail panel.
 *
 * Swaps out for the real stream later:
 *   const source = new EventSource(`/cases/${caseId}/events/stream`);
 *   source.onmessage = (e) => setEvents((prev) => [JSON.parse(e.data), ...prev].slice(0, MAX_EVENTS));
 * The shape of CaseEvent is already the intended SSE payload.
 */
export function useAgentEventStream(c: Pick<CaseDetail, "id" | "opened_at" | "state">): { events: CaseEvent[]; live: boolean } {
  const { id, opened_at, state } = c;
  const templates = useMemo(() => buildAgentEvents({ id, opened_at, state }), [id, opened_at, state]);
  const tick = useRef(0);
  const [events, setEvents] = useState<CaseEvent[]>(() => [...buildAgentEvents({ id, opened_at, state })].reverse());
  const [live, setLive] = useState(false);

  useEffect(() => {
    // Finished cases keep their history but are not live; do not invent new events.
    if (state === "closed" || state === "cancelled") return;

    tick.current = 0;
    const handle = window.setInterval(() => {
      tick.current += 1;
      const template = templates[tick.current % templates.length];
      const event: CaseEvent = {
        ...template,
        id: eventId(id, tick.current),
        at: new Date().toISOString(),
      };
      setEvents((prev) => [event, ...prev].slice(0, MAX_EVENTS));
      setLive(true);
    }, INTERVAL_MS);

    return () => window.clearInterval(handle);
  }, [id, state, templates]);

  return { events, live };
}
