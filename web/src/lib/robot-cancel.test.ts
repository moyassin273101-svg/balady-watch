import { describe, expect, it, vi } from "vitest";

import { cancelGateStep, type CancelGate, type CancelGateEvent } from "./robot-cancel";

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
