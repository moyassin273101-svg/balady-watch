"use client";

import { defaultBackoff, openEventStream, type EventStreamOptions, type StreamStatus } from "./event-stream";
import type { SseEvent } from "./sse";

/**
 * The live stream of one case, GET /cases/{id}/events/stream (lib/event-stream.ts): it stops
 * for good after the `case` event with a final state.
 */
export { defaultBackoff, type StreamStatus };
export type CaseStreamOptions = Omit<EventStreamOptions, "isFinal">;

const FINAL_CASE_STATES = new Set(["closed", "cancelled"]);

/** Open the stream; returns a function that closes it (nothing happens after close()). */
export function openCaseStream(caseId: number, options: CaseStreamOptions): () => void {
  return openEventStream(`/cases/${caseId}/events/stream`, { ...options, isFinal: isFinalCaseEvent });
}

/** True for the `case` event that closes the stream for good (closed / cancelled). */
export function isFinalCaseEvent(event: SseEvent): boolean {
  if (event.event !== "case") return false;
  try {
    return FINAL_CASE_STATES.has((JSON.parse(event.data) as { state?: string }).state ?? "");
  } catch {
    return false;
  }
}
