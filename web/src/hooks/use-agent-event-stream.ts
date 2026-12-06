"use client";

import { useEffect, useState } from "react";

import { buildAgentEvents } from "@/mocks/case-detail";
import type { CaseEvent, CaseOut } from "@/types";

/** How often a new mock event arrives. */
const INTERVAL_MS = 2500;
const MAX_EVENTS = 12;

/**
 * Mock live agent feed for the case detail panel.
 *
 * Swaps out for the real stream later:
 *   const source = new EventSource(`/cases/${caseId}/events/stream`);
 *   source.onmessage = (e) => setEvents((prev) => [JSON.parse(e.data), ...prev].slice(0, MAX_EVENTS));
 * The shape of CaseEvent is already the intended SSE payload.
 */
export function useAgentEventStream(c: CaseOut): { events: CaseEvent[]; live: boolean } {
  const [events, setEvents] = useState<CaseEvent[]>(() => [...buildAgentEvents(c)].reverse());
  const [live, setLive] = useState(false);

  useEffect(() => {
    // Finished cases keep their history but are not live; do not invent new events.
    if (c.state === "closed" || c.state === "cancelled") return;

    const templates = buildAgentEvents(c);
    let tick = 0;
    const id = window.setInterval(() => {
      tick += 1;
      const template = templates[tick % templates.length];
      const event: CaseEvent = { ...template, id: `${c.id}-live-${tick}`, at: new Date().toISOString() };
      setEvents((prev) => [event, ...prev].slice(0, MAX_EVENTS));
      setLive(true);
    }, INTERVAL_MS);

    return () => window.clearInterval(id);
  }, [c]);

  return { events, live };
}
