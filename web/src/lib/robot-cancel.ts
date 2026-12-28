import type { RobotRunDetail } from "@/types";

/**
 * The gate in front of «إلغاء التشغيل»: cancelling a run may stop the robot and leave the
 * portal action half-done, so the button only asks, and the dialog's confirm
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

/**
 * The buttons of a run's card. Cancel follows the API's `can_cancel` alone (the run is
 * queued, ready or running, and the caller is the account's robot operator or may cancel
 * any run): the run's status and the task are not asked again here. «تشغيل على جهازي» is
 * for a `ready` run of the caller's own task (`canRun`) that this tab has not launched.
 */
export function runCardActions(
  run: Pick<RobotRunDetail, "status" | "can_cancel">,
  canRun: boolean,
  launchedHere: boolean,
  error: string | null = null,
): { launch: boolean; cancel: boolean; visible: boolean } {
  const launch = canRun && run.status === "ready" && !launchedHere;
  const cancel = run.can_cancel === true;
  // An action's message stays after the run is cancelled and its buttons are gone.
  return { launch, cancel, visible: launch || cancel || error !== null };
}
