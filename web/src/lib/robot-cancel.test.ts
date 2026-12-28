import { describe, expect, it, vi } from "vitest";

import type { RobotRunStatus } from "@/types";

import { cancelGateStep, runCardActions, type CancelGate, type CancelGateEvent } from "./robot-cancel";

/** The card's wiring: the gate's state, and the cancel request it lets through. */
function card() {
  const cancelRobotRun = vi.fn();
  let gate: CancelGate = "closed";
  const press = (event: CancelGateEvent): void => {
    const step = cancelGateStep(gate, event);
    gate = step.gate;
    if (step.cancel) cancelRobotRun();
  };
  return { cancelRobotRun, press, gate: () => gate };
}

describe("the confirm in front of «إلغاء التشغيل»", () => {
  it("only asks when the button is pressed: nothing is cancelled", () => {
    const { cancelRobotRun, press, gate } = card();
    press("ask");
    expect(gate()).toBe("asking");
    expect(cancelRobotRun).not.toHaveBeenCalled();
  });

  it("cancels nothing when the operator goes back", () => {
    const { cancelRobotRun, press, gate } = card();
    press("ask");
    press("back");
    expect(gate()).toBe("closed");
    expect(cancelRobotRun).not.toHaveBeenCalled();
  });

  it("cancels once on confirm and closes the dialog", () => {
    const { cancelRobotRun, press, gate } = card();
    press("ask");
    press("confirm");
    expect(gate()).toBe("closed");
    expect(cancelRobotRun).toHaveBeenCalledTimes(1);
  });

  it("cancels nothing on a confirm that no dialog asked for (a second click)", () => {
    const { cancelRobotRun, press } = card();
    press("confirm");
    press("ask");
    press("confirm");
    press("confirm");
    expect(cancelRobotRun).toHaveBeenCalledTimes(1);
  });
});

describe("the run card's buttons", () => {
  const run = (status: RobotRunStatus, can_cancel: boolean) => ({ status, can_cancel });

  it("shows cancel whenever the API says can_cancel, also for a running run", () => {
    for (const status of ["queued", "ready", "running"] as const) {
      expect(runCardActions(run(status, true), true, false).cancel, status).toBe(true);
    }
  });

  it("shows cancel to a caller who may cancel but not run (cancel_any), and no launch", () => {
    const seen = { launch: false, cancel: true, visible: true };
    expect(runCardActions(run("running", true), false, false)).toEqual(seen);
    expect(runCardActions(run("ready", true), false, false)).toEqual(seen);
  });

  it("hides cancel when the API says no, whatever the status", () => {
    for (const status of ["queued", "ready", "running", "done", "cancelled", "failed", "expired"] as const) {
      expect(runCardActions(run(status, false), true, false).cancel, status).toBe(false);
    }
    // A field that is missing or not a boolean (an older API) is a no.
    expect(runCardActions({ status: "ready" } as never, true, false).cancel).toBe(false);
  });

  it("offers the launch only for a ready run of the caller's task that this tab did not launch", () => {
    expect(runCardActions(run("ready", true), true, false).launch).toBe(true);
    expect(runCardActions(run("ready", true), true, true).launch).toBe(false);
    expect(runCardActions(run("running", true), true, false).launch).toBe(false);
    expect(runCardActions(run("queued", true), true, false).launch).toBe(false);
  });
});
