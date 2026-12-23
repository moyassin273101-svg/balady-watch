import { describe, expect, it } from "vitest";

import { closeFor, dialogFor, type OpenDialog } from "./task-dialog";

describe("a dialog belongs to the task it was opened for", () => {
  const openForA: OpenDialog<"cancel"> = { taskId: 1, value: "cancel" };

  it("shows while its task is the current one", () => {
    expect(dialogFor(openForA, 1)).toBe("cancel");
  });

  it("hides when a refresh brings another task, so nothing typed for A goes to B", () => {
    expect(dialogFor(openForA, 2)).toBeNull();
    expect(dialogFor(null, 1)).toBeNull();
  });

  it("closes for its own task", () => {
    expect(closeFor(openForA, 1)).toBeNull();
  });

  it("a late answer for task A leaves the dialog opened for task B open", () => {
    const openForB: OpenDialog<true> = { taskId: 2, value: true };
    expect(closeFor(openForB, 1)).toBe(openForB);
    expect(closeFor(null, 1)).toBeNull();
  });
});
