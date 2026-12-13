/**
 * What a panel that lists items shows. A failed request is never "empty": the empty text
 * («لا توجد ...») is only for a request that succeeded and returned nothing.
 */
export type PanelState = "loading" | "error" | "empty" | "ready";

export interface PanelInput {
  isLoading: boolean;
  isError: boolean;
  /** Items on screen, from any source (the request, or the live stream). */
  count: number;
}

export function panelState({ isLoading, isError, count }: PanelInput): PanelState {
  if (count > 0) return "ready";
  if (isError) return "error";
  if (isLoading) return "loading";
  return "empty";
}

/** The message of a failed panel request: the API's Arabic text, or the panel's own. */
export function panelErrorMessage(error: unknown, fallback: string): string {
  if (typeof error === "object" && error !== null && "message" in error) {
    const message = (error as { message: unknown }).message;
    if (typeof message === "string" && message.trim() !== "") return message;
  }
  return fallback;
}
