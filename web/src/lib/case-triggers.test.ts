import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch } from "./api";
import { changeLines, changesOf, draftIssue, draftOf, listCaseTriggers, robotsFor, saveCaseTrigger, takesRobot, withTemplate } from "./case-triggers";
import { canOpenPage } from "./page-permissions";
import { visibleNavItems } from "@/components/layout/nav";
import * as gen from "@/schemas/generated/zod.gen";
import type { CaseTriggerOut } from "@/types";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return { ...actual, apiFetch: vi.fn() };
});
vi.mock("./oidc", () => ({ getAccessToken: async () => "token", renewSilently: async () => null, getUserManager: () => null }));
const fetchMock = vi.mocked(apiFetch);

beforeEach(() => {
  fetchMock.mockReset();
});

const labels = { noRobot: "none", robotOff: "off-robot", on: "on", off: "off" };
/** A suspended-license link: two templates with a robot step, robot 5 serves A, robot 6 serves B. */
const row: CaseTriggerOut = {
  id: 3, asset_kind: "balady", asset_kind_ar: "رخصة بلدي", trigger: "suspended", trigger_ar: "موقوفة",
  template_key: "tpl_a", robot_definition_id: null, robot_usable: false, enabled: false,
  updated_at: "2026-12-14T10:00:00", updated_by: null,
  templates: [
    { key: "tpl_a", name_ar: "قالب أ", robot_step_key: "step_a" },
    { key: "tpl_b", name_ar: "قالب ب", robot_step_key: "step_b" },
    { key: "tpl_renewal", name_ar: "قالب التجديد", robot_step_key: null },
  ],
  robots: [
    { id: 5, key: "robot_a", display_name_ar: "روبوت أ", template_key: "tpl_a" },
    { id: 6, key: "robot_b", display_name_ar: "روبوت ب", template_key: "tpl_b" },
  ],
};
const linked: CaseTriggerOut = { ...row, robot_definition_id: 5, robot_usable: true, enabled: true };

describe("what a row offers", () => {
  it("lists only the robots of the chosen template, none for a template without a robot step", () => {
    expect(robotsFor(row, "tpl_a").map((robot) => robot.id)).toEqual([5]);
    expect(robotsFor(row, "tpl_b").map((robot) => robot.id)).toEqual([6]);
    expect([takesRobot(row, "tpl_renewal"), robotsFor(row, "tpl_renewal").length]).toEqual([false, 0]);
    expect(robotsFor(row, "no_such_template")).toEqual([]);
  });

  it("drops the robot when another template is chosen and keeps it for the same one", () => {
    expect(withTemplate(linked, draftOf(linked), "tpl_b")).toEqual({ template_key: "tpl_b", robot_definition_id: null, enabled: true });
    expect(withTemplate(linked, draftOf(linked), "tpl_a").robot_definition_id).toBe(5);
    const away = withTemplate(linked, draftOf(linked), "tpl_b");
    expect(withTemplate(linked, away, "tpl_a")).toEqual(draftOf(linked));
  });
});

describe("what is sent", () => {
  it("nothing when nothing changed", () => {
    expect(changesOf(linked, draftOf(linked))).toBeNull();
  });

  it.each([
    ["enabled only", row, { ...draftOf(row), enabled: true }, { enabled: true }],
    ["robot only", row, { ...draftOf(row), robot_definition_id: 5 }, { robot_definition_id: 5 }],
    ["robot removed", linked, { ...draftOf(linked), robot_definition_id: null }, { robot_definition_id: null }],
    ["template with its robot", row, { ...draftOf(row), template_key: "tpl_b", robot_definition_id: 6 }, { template_key: "tpl_b", robot_definition_id: 6 }],
    ["template that clears the robot", linked, { ...draftOf(linked), template_key: "tpl_b", robot_definition_id: null }, { template_key: "tpl_b", robot_definition_id: null }],
  ])("%s", (_name, saved, draft, patch) => {
    expect(changesOf(saved, draft)).toEqual(patch);
    expect(gen.zCaseTriggerPatch.safeParse(patch).success).toBe(true);
  });

  it("refuses a template or robot the row does not offer, before any request", async () => {
    expect(draftIssue(row, { ...draftOf(row), template_key: "tpl_other" })).toBe("caseTriggers.templateNotOffered");
    expect(draftIssue(row, { ...draftOf(row), robot_definition_id: 6 })).toBe("caseTriggers.robotNotOffered");
    expect(draftIssue(row, { ...draftOf(row), robot_definition_id: 99 })).toBe("caseTriggers.robotNotOffered");
    expect(draftIssue(row, { ...draftOf(row), template_key: "tpl_renewal", robot_definition_id: 5 })).toBe("caseTriggers.robotNotOffered");
    await expect(saveCaseTrigger(row, { ...draftOf(row), robot_definition_id: 99 })).rejects.toBeInstanceOf(ApiError);
    await expect(saveCaseTrigger(row, draftOf(row))).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("a linked robot that was disabled may stay while another field changes", () => {
    const stale: CaseTriggerOut = { ...row, robot_definition_id: 42, enabled: true };
    expect(draftIssue(stale, { ...draftOf(stale), enabled: false })).toBeNull();
    expect(changesOf(stale, { ...draftOf(stale), enabled: false })).toEqual({ enabled: false });
  });

  it("sends a PATCH with the changed fields only and returns the saved row", async () => {
    fetchMock.mockResolvedValueOnce({ data: { ...row, enabled: true }, total: null } as never);
    const saved = await saveCaseTrigger(row, { ...draftOf(row), enabled: true });
    expect(saved.enabled).toBe(true);
    const [path, init] = fetchMock.mock.calls[0];
    expect([path, init?.method, init?.body]).toEqual(["/admin/case-triggers/3", "PATCH", JSON.stringify({ enabled: true })]);
  });

  it("reads the list from the admin route", async () => {
    fetchMock.mockResolvedValueOnce({ data: [row], total: null } as never);
    expect(await listCaseTriggers()).toEqual([row]);
    expect(fetchMock.mock.calls[0][0]).toBe("/admin/case-triggers");
    expect(gen.zListCaseTriggersAdminCaseTriggersGetResponse.safeParse([row]).success).toBe(true);
  });
});

describe("the confirmation's before and after", () => {
  it("lists every changed field and only those", () => {
    expect(changeLines(row, { template_key: "tpl_b", robot_definition_id: 6, enabled: true }, labels)).toEqual([
      { field: "template", before: "قالب أ", after: "قالب ب" },
      { field: "robot", before: "none", after: "روبوت ب" },
      { field: "enabled", before: "off", after: "on" },
    ]);
    expect(changeLines(linked, { ...draftOf(linked), enabled: false }, labels)).toEqual([{ field: "enabled", before: "on", after: "off" }]);
    expect(changeLines(linked, draftOf(linked), labels)).toEqual([]);
  });

  it("names a linked robot that is no longer offered as disabled", () => {
    const stale: CaseTriggerOut = { ...row, robot_definition_id: 42 };
    expect(changeLines(stale, { ...draftOf(stale), robot_definition_id: null }, labels)).toEqual([{ field: "robot", before: "off-robot", after: "none" }]);
  });
});

describe("who sees the page", () => {
  const manager = ["assets:read", "assets:update", "cases:read", "tasks:read", "imports:create", "robots:diagnose"];
  it.each([
    ["the admin's wildcard", ["*:*"], true],
    ["the permission itself", ["case_triggers:manage"], true],
    ["a licensing manager", manager, false],
    ["robots:manage alone", ["robots:manage"], false],
    ["nobody", [], false],
  ])("%s", (_name, permissions, allowed) => {
    expect(canOpenPage(permissions, "/admin/case-triggers")).toBe(allowed);
    expect(visibleNavItems(permissions).some((item) => item.href === "/admin/case-triggers")).toBe(allowed);
  });
});
