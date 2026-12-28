/**
 * The gate in front of «إلغاء التشغيل»: cancelling a run stops the robot at once and may
 * leave the portal action half-done, so the button only asks, and the dialog's confirm
 * button is the one step that cancels. No React here: the card keeps the state.
 */
export type CancelGate = "closed" | "asking";
export type CancelGateEvent = "ask" | "back" | "confirm";

export interface CancelGateStep {
  gate: CancelGate;
  /** True for one step only: a confirm while the dialog is asking. */
  cancel: boolean;
}

export function cancelGateStep(gate: CancelGate, event: CancelGateEvent): CancelGateStep {
  if (event === "ask") return { gate: "asking", cancel: false };
  // A confirm with no dialog asking (a second click, a stale handler) cancels nothing.
  return { gate: "closed", cancel: event === "confirm" && gate === "asking" };
}
